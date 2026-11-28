#!/usr/bin/env python3
"""Compile exact functions extracted from current GBK firmware; stdlib + host GCC only.

Run from any cwd: python /path/to/TEST2/checks/host_regression.py
Explicit relative --project and --gcc paths are resolved from the caller's cwd.
All generated artifacts stay beside this script under _build/<project>/.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
GCC = shutil.which('gcc')


def masked(text):
    # Keep offsets/newlines; declarations in comments and strings cannot be functions.
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                  lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]),
                  text, flags=re.S)


def function(text, name, filename):
    clean = masked(text)
    pattern = (r'(?m)^[ \t]*(?:[A-Za-z_]\w*[ \t*]+)+' + re.escape(name)
               + r'\s*\([^;{}]*\)\s*\{')
    matches = list(re.finditer(pattern, clean))
    if len(matches) != 1:
        raise ValueError(f"{filename}: expected one definition of {name}, found {len(matches)}")
    match = matches[0]
    depth = 1
    end = match.end()
    while depth and end < len(clean):
        depth += (clean[end] == '{') - (clean[end] == '}')
        end += 1
    if depth:
        raise ValueError(f"{filename}: unterminated {name}")
    line = text[:match.start()].count('\n') + 1
    return f'#line {line} "{filename}"\n' + text[match.start():end] + '\n'


COMMON = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define UI_TEXT 1
#define UI_BACKGROUND 2
#define UI_SCHOOL 3
#define UI_GROUP 4
#define UI_BORDER 5
#define MAGENTA 6
#define CHECK(c, message) do { if(!(c)) { fprintf(stderr, "%s (line %d)\n", message, __LINE__); return 1; } } while(0)
'''

KEY_STUB = r'''
static int pin1 = 0, pin2 = 1;
#define KEY1 pin1
#define KEY2 pin2
'''
KEY_TEST = r'''
static int sample(int key) {
    pin1 = key == 1;
    pin2 = key != 2;
    return Key_GetValue();
}
int main(int argc, char **argv) {
    int key, i, total;
    CHECK(argc == 2, "missing case");
    if(!strcmp(argv[1], "bounce")) {
        for(key=1; key<=2; key++) {
            for(i=0; i<2; i++) CHECK(sample(key)==0, "short press emitted");
            for(i=0; i<5; i++) CHECK(sample(0)==0, "short press was accepted");
            for(i=0; i<10; i++) {
                CHECK(sample(key)==0, "press bounce emitted");
                CHECK(sample(0)==0, "press bounce accumulated");
            }
        }
    } else if(!strcmp(argv[1], "release_bounce")) {
        for(i=0; i<3; i++) CHECK(sample(1)==0, "press emitted");
        CHECK(sample(0)==0, "one release sample emitted: release debounce missing");
        for(i=0; i<5; i++) CHECK(sample(1)==0, "release bounce retriggered");
        CHECK(sample(0)==0 && sample(0)==0, "release accepted before three samples");
        CHECK(sample(0)==1, "stable release lost");
    } else if(!strcmp(argv[1], "key1") || !strcmp(argv[1], "key2")) {
        key = argv[1][3]-'0';
        for(i=0; i<3; i++) CHECK(sample(key)==0, "press must not emit");
        CHECK(sample(0)==0 && sample(0)==0, "release accepted before three samples");
        CHECK(sample(0)==key, "stable release must emit key once");
        for(i=0; i<100; i++) CHECK(sample(0)==0, "released key repeated");
    } else if(!strcmp(argv[1], "hold") || !strcmp(argv[1], "wrap")) {
        int count = !strcmp(argv[1], "wrap") ? 65536 : 1000;
        for(key=1; key<=2; key++) {
            for(i=0; i<count; i++) CHECK(sample(key)==0, "held key repeated");
            total=0;
            for(i=0; i<4; i++) total += sample(0);
            CHECK(total==key, "held key release lost (counter may wrap)");
            for(i=0; i<100; i++) CHECK(sample(0)==0, "long press repeated after release");
        }
    } else CHECK(0, "unknown key case");
    return 0;
}
'''

NTP_STUB = r'''
static uint8_t sent[32];
static unsigned sent_len, send_calls;
#define USART2 2
#define USART_FLAG_TC 1
#define RESET 0
static int USART_GetFlagStatus(int port, int flag) { (void)port; (void)flag; return 1; }
static void USART_SendData(int port, uint8_t data) {
    (void)port;
    if(sent_len >= sizeof(sent)) { fprintf(stderr,"excess serial output\n"); exit(1); }
    sent[sent_len++]=data;
}
'''
NTP_BOUNDARY = r'''
static void checked_send(uint8_t *data, unsigned len, size_t object_size) {
    if(len != 5 || object_size != 5 || len > sizeof(sent)) {
        fprintf(stderr, "NTP length=%u object_size=%llu; expected exactly 5, no overread\n", len, (unsigned long long)object_size);
        exit(1);
    }
    Usart2_SendBuff(data, len); send_calls++;
}
#define Usart2_SendBuff(p, n) checked_send((uint8_t *)(p), (n), sizeof(p))
static void Usart2_SendString(char *data) {
    (void)data;
    fprintf(stderr, "NTP used unbounded string sender on non-NUL 5-byte array (overread)\n");
    exit(1); /* Refuse before the old sender reads beyond the actual object. */
}
'''
NTP_TEST = r'''
int main(void) {
    const uint8_t expected[5] = {0xA5,0xA5,0x02,0x02,0x04};
    Ble_SendNTPCmd();
    CHECK(send_calls==1 && sent_len==5, "NTP must make one exact-length send");
    CHECK(!memcmp(sent,expected,5), "NTP bytes differ");
    return 0;
}
'''

BLUE_STUB = r'''
typedef struct { volatile uint32_t SR, DR; } USART_TypeDef;
static USART_TypeDef usart1, usart2;
#define USART1 (&usart1)
#define USART2 (&usart2)
#define USART_IT_RXNE 1
#define USART_IT_IDLE 2
static int interrupt_kind, adjust_calls, fill_calls, frame_calls;
static int USART_GetITStatus(USART_TypeDef *u, int flag) { (void)u; return interrupt_kind==flag; }
static void USART_ClearITPendingBit(USART_TypeDef *u, int flag) { (void)u; (void)flag; }
static struct tm nowtime2;
static uint8_t mode=1;
static void RTC_Adjust(void) { adjust_calls++; }
static void LCD_Fill(int x0,int y0,int x1,int y1,int color) {
    (void)color; if(x0==0 && y0==0 && x1>=128 && y1>=160) fill_calls++;
}
static void LCD_DrawUiFrame(void) { frame_calls++; }
/* The firmware functions are unchanged. A larger enclosing test object catches
   old array overflow without overwriting unrelated host globals. */
static struct { uint8_t bytes[30], guard[128]; } rx_storage;
#define blueBuff rx_storage.bytes
'''
BLUE_TEST = r'''
static void setup(int year,int month,int day,int hour,int minute,int second,int length) {
    memset(&rx_storage,0,sizeof(rx_storage));
    memset(rx_storage.guard,0xCC,sizeof(rx_storage.guard));
    blueBuff[0]=0xA5; blueBuff[1]=0xA5; blueBuff[2]=0x02;
    blueBuff[4]=year>>8; blueBuff[5]=year;
    blueBuff[6]=month; blueBuff[7]=day; blueBuff[8]=hour; blueBuff[9]=minute; blueBuff[10]=second;
    recvCount=length; recvflag=1; RESET_OVERFLOW;
    memset(&nowtime2,0,sizeof(nowtime2));
    adjust_calls=fill_calls=frame_calls=0;
}
static int clean(void) {
    int i;
    CHECK(recvCount==0 && recvflag==0 && OVERFLOW_CLEAR, "receive ownership not reset");
    for(i=0;i<30;i++) CHECK(blueBuff[i]==0, "receive bytes not cleared");
    for(i=0;i<128;i++) CHECK(rx_storage.guard[i]==0xCC, "RX wrote beyond 30-byte buffer");
    CHECK(fill_calls==0 && frame_calls==0, "analysis performed full-screen redraw");
    return 0;
}
int main(int argc,char **argv) {
    int i;
    CHECK(argc==2,"missing case");
    if(!strcmp(argv[1],"short")) {
        for(i=0;i<11;i++) {
            setup(2026,11,26,12,34,56,i); /* Valid stale tail must not rescue a short frame. */
            Blue_Analysis();
            CHECK(adjust_calls==0,"short frame accepted");
            CHECK(nowtime2.tm_year==0,"short frame changed date");
            CHECK(clean()==0,"short frame cleanup failed");
        }
    } else if(!strcmp(argv[1],"invalid")) {
        const int bad[][6] = {
            {1969,12,31,12,0,0},{2100,1,1,12,0,0},{2026,0,1,0,0,0},
            {2026,13,1,0,0,0},{2026,1,0,0,0,0},{2026,1,32,0,0,0},
            {2026,4,31,0,0,0},{2025,2,29,0,0,0},{2026,2,30,0,0,0},
            {2026,1,1,24,0,0},{2026,1,1,0,60,0},{2026,1,1,0,0,60}
        };
        for(i=0;i<(int)(sizeof(bad)/sizeof(bad[0]));i++) {
            setup(bad[i][0],bad[i][1],bad[i][2],bad[i][3],bad[i][4],bad[i][5],11);
            Blue_Analysis();
            CHECK(adjust_calls==0,"invalid calendar date/time accepted");
            CHECK(nowtime2.tm_year==0,"invalid date changed RTC input");
            CHECK(clean()==0,"invalid frame cleanup failed");
        }
    } else if(!strcmp(argv[1],"header")) {
        for(i=0;i<3;i++) {
            setup(2026,11,26,12,34,56,11); blueBuff[i]=0;
            Blue_Analysis(); CHECK(adjust_calls==0,"invalid header accepted");
            CHECK(clean()==0,"header cleanup failed");
        }
    } else if(!strcmp(argv[1],"valid")) {
        const int dates[][3]={{1970,1,1},{2000,2,29},{2024,2,29},{2026,11,26},{2099,12,31}};
        for(i=0;i<5;i++) {
            setup(dates[i][0],dates[i][1],dates[i][2],23,59,59,11);
            Blue_Analysis(); CHECK(adjust_calls==1,"valid date not adjusted exactly once");
            CHECK(nowtime2.tm_year==dates[i][0]-1900 && nowtime2.tm_mon==dates[i][1]-1 &&
                  nowtime2.tm_mday==dates[i][2] && nowtime2.tm_hour==23 &&
                  nowtime2.tm_min==59 && nowtime2.tm_sec==59,"parsed time differs");
            CHECK(clean()==0,"valid frame cleanup/full-screen redraw failed");
            Blue_Analysis(); CHECK(adjust_calls==1,"frame replayed without IDLE");
        }
    } else if(!strcmp(argv[1],"overflow")) {
        uint8_t prefix[30];
        setup(2026,11,26,12,34,56,11); memcpy(prefix,blueBuff,30);
        recvCount=0; recvflag=0;
        for(i=0;i<100;i++) {
            interrupt_kind=USART_IT_RXNE; USART2->DR=i<30 ? prefix[i] : (uint8_t)i;
            USART2_IRQHandler();
        }
        /* Collect every independent failure after the full 100-byte burst. */
        int bounded=recvCount==30, intact=!memcmp(blueBuff,prefix,30), guard_ok=1;
        for(i=0;i<128;i++) if(rx_storage.guard[i]!=0xCC) guard_ok=0;
        interrupt_kind=USART_IT_IDLE; USART2_IRQHandler();
        uint8_t frozen[30]; memcpy(frozen,blueBuff,30);
        interrupt_kind=USART_IT_RXNE; USART2->DR=0xEE; USART2_IRQHandler();
        CHECK(!memcmp(frozen,blueBuff,30),"completed frame changed before analysis");
        Blue_Analysis();
        if(!bounded || !intact || !guard_ok || adjust_calls) {
            fprintf(stderr,"100 RX bytes: count_bounded=%d first30_intact=%d canary_intact=%d overflow_rejected=%d\n",
                    bounded,intact,guard_ok,adjust_calls==0); return 1;
        }
        CHECK(clean()==0,"overflow cleanup failed");
        setup(2026,11,26,12,34,56,11); Blue_Analysis();
        CHECK(adjust_calls==1,"receiver did not recover after overflow");
        CHECK(clean()==0,"post-overflow cleanup failed");
    } else CHECK(0,"unknown Bluetooth case");
    return 0;
}
'''

VIEW_STUB = r'''
static char calls[128]; static int used, delays;
static void record(char c) { if(used<127) calls[used++]=c; }
static void LCD_DrawUiFrame(void) { record('F'); }
static void LCD_DrawClockFrame(void) { record('F'); }
static void Display_Reset(void) {}
static void Sensor_Enter(void) {}
static void HeartSound_SetPage(u8 active) { (void)active; }
static void Sensor(void) { record('S'); }
static void Display_Time(void) { record('T'); }
static void Display_Dial(void) { record('D'); }
static void Delay_ms(unsigned ms) { (void)ms; delays++; record('!'); }
static void LCD_ShowChinese(int x,int y,u8 *s,int c,int b,int z,int m) {
    (void)x;(void)y;(void)s;(void)c;(void)b;(void)z;(void)m; record('X');
}
'''
VIEW_TEST = r'''
int main(int argc,char **argv) {
    CHECK(argc==2,"missing case");
    if(!strcmp(argv[1],"view1")) {
        Show_view1(); Show_view1();
        if(delays || strcmp(calls,"FSFS")) {
            fprintf(stderr,"Show_view1 calls=%s delays=%d; expected FSFS,0\n",calls,delays); return 1;
        }
    } else {
        Show_view2(); Show_view2();
        if(delays || strcmp(calls,"FTDFTD")) {
            fprintf(stderr,"Show_view2 calls=%s delays=%d; expected FTDFTD,0\n",calls,delays); return 1;
        }
    }
    return 0;
}
'''

DISPLAY_STUB = r'''
static u32 sec_time;
static u8 timeValid;
static char buf[256];
static struct tm now_time, fixture_time;
static unsigned text_calls, out_of_bounds;
static uint32_t RTC_GetCounter(void) { return 1795651200; }
/* The LCD geometry check needs deterministic broken-down time, not host timezone
   or the ARM-vs-host time_t ABI; localtime is intentionally a hardware boundary. */
static struct tm *fixture_localtime(const void *value) { (void)value; return &fixture_time; }
#define localtime fixture_localtime
static void LCD_ShowChar(unsigned x,unsigned y,u8 ch,int c,int b,unsigned size,int mode) {
    (void)c;(void)b;(void)mode;
    unsigned width=size/2;
    text_calls++;
    if(x+width>128 || y+size>160) {
        fprintf(stderr,"glyph '%c' bounds=(%u,%u)-(%u,%u), screen=128x160\n",ch,x,y,x+width,y+size);
        out_of_bounds++;
    }
}
'''
DISPLAY_TEST = r'''
int main(void) {
    const int years[]={1970,2000,2026,2099};
    unsigned i;
    for(i=0;i<sizeof(years)/sizeof(years[0]);i++) {
        fixture_time.tm_year=years[i]-1900; fixture_time.tm_mon=11; fixture_time.tm_mday=31;
        fixture_time.tm_hour=23; fixture_time.tm_min=59; fixture_time.tm_sec=59;
        text_calls=0; timeValid=0; Display_Time(); CHECK(text_calls>0,"time drew no text");
    }
    CHECK(out_of_bounds==0,"Display_Time text exceeds physical LCD");
    return 0;
}
'''


def run(project, gcc):
    build = HERE / '_build' / project.name
    build.mkdir(parents=True, exist_ok=True)
    (build / 'results.json').unlink(missing_ok=True)  # Never leave a stale passing report after extraction fails.
    paths = {'key': 'user/api/key.c', 'blue': 'user/api/blu.c',
             'main': 'user/main.c', 'rtc': 'user/api/rtc.c', 'lcd': 'user/api/lcd.c'}
    raw = {name: (project / path).read_bytes() for name, path in paths.items()}
    source = {name: data.decode('gbk') for name, data in raw.items()}
    manifest = {paths[name]: hashlib.sha256(data).hexdigest() for name, data in raw.items()}
    results = []

    def report(name, ok, detail=''):
        results.append({'name': name, 'passed': ok, 'detail': detail.strip()})
        print(f"{'PASS' if ok else 'FAIL'} {name}" + (f": {detail.strip()}" if detail.strip() else ''))

    def fn(file, name):
        return function(source[file], name, paths[file])

    try:
        entry = fn('main', 'main')
        fn('main', 'Main_word')
        CHECK_MODE = re.search(r'\buint8_t\s+mode\s*=', masked(source['main']))
        if not CHECK_MODE or not all(name+'(' in re.sub(r'\s+', '', entry)
                                     for name in ['Main_word', 'Show_view1', 'Show_view2']):
            raise ValueError('main/mode/Main_word or view dispatch missing')
        report('source.main_entry_and_modes', True)
    except ValueError as exc:
        report('source.main_entry_and_modes', False, str(exc))

    groups = []
    groups.append(('key', COMMON+KEY_STUB+fn('key','Key_GetValue')+KEY_TEST,
                   ['bounce','release_bounce','key1','key2','hold','wrap']))
    groups.append(('ntp', COMMON+NTP_STUB+fn('blue','Usart2_SendBuff')+NTP_BOUNDARY+
                   fn('blue','Ble_SendNTPCmd')+NTP_TEST, ['exact5']))
    blue_mask = masked(source['blue'])
    if not re.search(r'\buint8_t\s+blueBuff\s*\[\s*30\s*\]', blue_mask):
        raise ValueError('RX fixture requires the actual blueBuff declaration to be uint8_t[30]')
    decls = []
    for name in ['recvCount','recvflag','recvOverflow','BluValue','viewflag']:
        match = re.search(r'(?m)^[ \t]*(?:(?:static|volatile)\s+)*uint8_t\s+'+name+r'\s*=[^;]*;', blue_mask)
        if match:
            decls.append(source['blue'][match.start():match.end()])
    overflow = bool(re.search(r'\brecvOverflow\b', blue_mask))
    switches = ('\n#define RESET_OVERFLOW recvOverflow=0\n#define OVERFLOW_CLEAR (recvOverflow==0)\n'
                if overflow else '\n#define RESET_OVERFLOW ((void)0)\n#define OVERFLOW_CLEAR 1\n')
    blue = (COMMON+BLUE_STUB+'\n'.join(decls)+'\nint y,m1,d,h,mi,s;\n'+switches+
            fn('blue','USART2_IRQHandler')+fn('blue','Blue_Analysis')+BLUE_TEST)
    groups.append(('blue', blue, ['short','invalid','header','valid','overflow']))
    heart = fn('main','Show_Heart') if re.search(r'\bShow_Heart\s*\(', masked(source['main'])) else ''
    groups.append(('views',COMMON+VIEW_STUB+heart+fn('main','Show_view1')+fn('main','Show_view2')+VIEW_TEST,
                   ['view1','view2']))
    groups.append(('display',COMMON+DISPLAY_STUB+fn('lcd','LCD_ShowString')+
                   fn('rtc','Display_Time')+DISPLAY_TEST,['bounds']))

    commands = []
    for group, code, cases in groups:
        cfile, exe = build / (group+'.c'), build / (group+'.exe')
        cfile.write_text(code, encoding='utf-8')
        command = [str(gcc), '-std=c99', '-O0', '-Wall', '-Wextra', '-Werror=implicit-function-declaration',
                   '-o', str(exe), str(cfile)]
        commands.append(subprocess.list2cmdline(command))
        compiled = subprocess.run(command, capture_output=True, text=True, errors='replace')
        (build / (group+'.compile.log')).write_text(compiled.stdout+compiled.stderr, encoding='utf-8')
        if compiled.returncode:
            report(group+'.compile', False, compiled.stdout+compiled.stderr)
            continue
        for case in cases:
            command = [str(exe), case]
            commands.append(subprocess.list2cmdline(command))
            try:
                result = subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=5)
                report(group+'.'+case,result.returncode==0,result.stdout+result.stderr or
                       (f'exit={result.returncode}' if result.returncode else ''))
            except subprocess.TimeoutExpired:
                report(group+'.'+case,False,'timeout after 5 seconds')
    report('source.unchanged_during_run',
           all((project / paths[name]).read_bytes() == data for name, data in raw.items()),
           '')
    summary = {'project': str(project), 'encoding': 'GBK', 'gcc': str(gcc),
               'source_sha256': manifest, 'commands': commands, 'results': results,
               'passed': sum(r['passed'] for r in results), 'failed': sum(not r['passed'] for r in results)}
    (build / 'results.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f"RESULT {project.name}: {summary['passed']} passed, {summary['failed']} failed")
    print('Evidence:',build / 'results.json')
    return bool(summary['failed'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=HERE.parent, help='firmware root; relative paths use cwd, default: script parent project')
    parser.add_argument('--gcc', type=Path, default=GCC, help='GCC executable path; default: gcc on PATH; relative paths use cwd')
    args = parser.parse_args()
    if args.gcc is None:
        parser.error('gcc not found on PATH; pass --gcc /path/to/gcc')
    try:
        sys.exit(run(args.project.resolve(), args.gcc.resolve()))
    except (OSError,ValueError) as exc:
        print('ERROR:',exc,file=sys.stderr)
        sys.exit(2)

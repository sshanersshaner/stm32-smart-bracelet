#!/usr/bin/env python3
"""Focused test3 checks: compile actual GBK C functions with stdlib + MinGW GCC.

Run from any cwd: python /path/to/TEST2/checks/test3_regression.py
Explicit relative --project and --gcc paths are resolved from the caller's cwd.
Generated C/executables live only in a temporary directory. No firmware is edited.
Per-case results and source hashes are saved beside this script in test3_results.json.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
GCC = shutil.which('gcc')


def masked(text):
    pattern = r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\''
    return re.sub(pattern, lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]), text, flags=re.S)


def function(text, name, filename):
    clean = masked(text)
    matches = list(re.finditer(r'(?m)^[ \t]*(?:[A-Za-z_]\w*[ \t*]+)+' + re.escape(name) + r'\s*\([^;{}]*\)\s*\{', clean))
    if len(matches) != 1:
        raise ValueError(f'{filename}: expected one {name} definition, found {len(matches)}')
    match = matches[0]
    depth, end = 1, match.end()
    while depth and end < len(clean):
        depth += (clean[end] == '{') - (clean[end] == '}')
        end += 1
    if depth:
        raise ValueError(f'{filename}: unclosed {name}')
    line = text[:match.start()].count('\n') + 1
    return f'\n#line {line} "{filename}"\n' + text[match.start():end] + '\n'


COMMON = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <math.h>
#include <stdbool.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define UI_TEXT 1
#define UI_BACKGROUND 2
#define UI_SCHOOL 3
#define UI_GROUP 4
#define UI_BORDER 5
#define CHECK(c,m) do { if(!(c)) { fprintf(stderr,"%s:%d: %s\n",__FILE__,__LINE__,m); return 1; } } while(0)
'''

SOUND_STUB = r'''
static int beep, beep_on_calls, beep_off_calls;
static u32 primask;
static u32 __get_PRIMASK(void) { return primask; }
static void __disable_irq(void) { primask = 1; }
static void __set_PRIMASK(u32 mask) { primask = mask; }
static void set_beep(int value) { beep = !!value; if(beep) beep_on_calls++; else beep_off_calls++; }
#define BEEP(x) set_beep(x)
#define TIM3 3
#define TIM_IT_Update 1
#define ADC1 1
#define RESET 0
static int pending = 1, cleared, adc = 2800;
static int TIM_GetITStatus(int timer,int flag) { (void)timer;(void)flag; return pending; }
static void TIM_ClearITPendingBit(int timer,int flag) { (void)timer;(void)flag; pending = 0; cleared++; }
static u16 ADC_GetConversionValue(int id) { (void)id; return adc; }
'''
SOUND_TEST = r'''
static int ticks(int count) { while(count--) HeartSound_Tick2ms(); return beep; }
int main(int argc,char **argv) {
    int i;
    CHECK(argc==2,"missing sound case");
    CHECK(HEART_BEEP_MS==80,"acceptance requires 80ms duration");
    if(!strcmp(argv[1],"default_offpage")) {
        CHECK(!heartSoundPage && !HeartSound_IsMuted() && !heartSoundTicks && !beep,"initial state differs");
        for(i=0;i<100;i++) { HeartSound_OnBeat(); HeartSound_Tick2ms(); }
        CHECK(!beep && !beep_on_calls && !heartSoundTicks,"offpage beat sounded");
    } else if(!strcmp(argv[1],"duration80ms")) {
        HeartSound_SetPage(1); HeartSound_OnBeat();
        CHECK(beep && heartSoundTicks==40,"beat does not start 40-tick pulse");
        for(i=1;i<40;i++) { HeartSound_Tick2ms(); CHECK(beep,"pulse stopped before 80ms"); }
        HeartSound_Tick2ms(); CHECK(!beep && !heartSoundTicks,"pulse exceeded 80ms");
        ticks(1000); CHECK(!beep && !heartSoundTicks,"countdown wrapped or replayed");
    } else if(!strcmp(argv[1],"mute_immediate")) {
        HeartSound_SetPage(1); HeartSound_OnBeat(); ticks(7); HeartSound_Toggle();
        CHECK(HeartSound_IsMuted() && !beep && !heartSoundTicks,"mute did not stop active pulse immediately");
        for(i=0;i<100;i++) { HeartSound_OnBeat(); HeartSound_Tick2ms(); CHECK(!beep,"muted beat sounded"); }
        CHECK(beep_on_calls==1,"muted events started pulses");
    } else if(!strcmp(argv[1],"unmute_nextbeat")) {
        HeartSound_SetPage(1); HeartSound_Toggle(); HeartSound_OnBeat(); HeartSound_Toggle();
        CHECK(!HeartSound_IsMuted() && !beep && !heartSoundTicks,"unmute replayed old beat");
        ticks(100); CHECK(!beep && !beep_on_calls,"unmute started without new beat");
        HeartSound_OnBeat(); CHECK(beep && heartSoundTicks==40,"new beat after unmute lost");
    } else if(!strcmp(argv[1],"leave_reenter")) {
        HeartSound_SetPage(1); HeartSound_OnBeat(); HeartSound_SetPage(0);
        CHECK(!beep && !heartSoundTicks,"page exit did not stop immediately");
        for(i=0;i<100;i++) { HeartSound_OnBeat(); HeartSound_Tick2ms(); }
        HeartSound_SetPage(1); ticks(100);
        CHECK(!beep && beep_on_calls==1,"offpage beats replayed on entry");
        HeartSound_OnBeat(); CHECK(beep,"next page-local beat missing");
        HeartSound_Toggle(); HeartSound_SetPage(0); HeartSound_SetPage(1);
        CHECK(HeartSound_IsMuted(),"page transition lost mute preference");
    } else if(!strcmp(argv[1],"repeated_beats")) {
        HeartSound_SetPage(1);
        for(i=0;i<20;i++) { HeartSound_OnBeat(); CHECK(beep && heartSoundTicks==40,"repeated beat lost"); ticks(9); }
        CHECK(ticks(30),"restarted pulse expired early");
        CHECK(!ticks(1),"restarted pulse did not expire");
        HeartSound_OnBeat(); CHECK(beep,"beat after expired pulse lost");
    } else if(!strcmp(argv[1],"interrupt_mask")) {
        primask=1; HeartSound_SetPage(1); CHECK(primask==1,"SetPage enabled previously disabled interrupts");
        HeartSound_Toggle(); CHECK(primask==1,"Toggle enabled previously disabled interrupts");
        primask=0; HeartSound_SetPage(1); CHECK(!primask,"SetPage left interrupts disabled");
        HeartSound_Toggle(); CHECK(!primask,"Toggle left interrupts disabled");
    } else if(!strcmp(argv[1],"isr_firstbeat")) {
        HeartSound_SetPage(1); sampleCounter=600; adc=2800; pending=1;
        TIM3_IRQHandler();
        CHECK(cleared==1 && !pending,"first beat returned before clearing IRQ");
        CHECK(!firstBeat && secondBeat && !beep_on_calls && !QS,"unreliable first beat sounded");
        CHECK(sampleCounter==602,"first beat ISR did not sample");
    } else if(!strcmp(argv[1],"isr_beat_and_duration")) {
        HeartSound_SetPage(1); firstBeat=false; secondBeat=true; sampleCounter=600; adc=2800;
        TIM3_IRQHandler();
        CHECK(beep && heartSoundTicks==40 && QS,"qualified ISR beat did not start pulse");
        adc=0;
        for(i=0;i<39;i++) { pending=1; TIM3_IRQHandler(); CHECK(beep,"ISR pulse shorter than 80ms"); }
        pending=1; TIM3_IRQHandler(); CHECK(!beep && cleared==41,"ISR did not stop 80ms pulse");
    } else if(!strcmp(argv[1],"isr_no_pending")) {
        HeartSound_SetPage(1); HeartSound_OnBeat(); pending=0; TIM3_IRQHandler();
        CHECK(heartSoundTicks==40 && !cleared && !sampleCounter,"spurious ISR altered timing");
    } else CHECK(0,"unknown sound case");
    return 0;
}
'''

LCD_STUB = r'''
static u16 fb[160][128];
static unsigned long writes;
static unsigned out_of_bounds;
static void LCD_DrawPoint(u16 x,u16 y,u16 color) {
    writes++;
    if(x>=128 || y>=160) { out_of_bounds++; return; }
    fb[y][x]=color;
}
static void LCD_ShowChar(u16 x,u16 y,u8 ch,u16 fg,u16 bg,u8 size,u8 mode) {
    unsigned xx,yy; (void)mode;
    for(yy=0;yy<size;yy++) for(xx=0;xx<size/2;xx++) {
        /* Deterministic nonempty glyph at the real size; font SPI is a boundary. */
        unsigned bit = ch!=' ' && ((xx+yy+ch)%5==0 || (xx==1 && yy>1 && yy<size-2));
        LCD_DrawPoint(x+xx,y+yy,bit?fg:bg);
    }
}
static void canvas(void) {
    unsigned x,y;
    for(y=0;y<160;y++) for(x=0;x<128;x++) fb[y][x]=UI_BACKGROUND;
    for(x=0;x<128;x++) { fb[0][x]=99; fb[159][x]=99; }
    for(y=0;y<160;y++) { fb[y][0]=99; fb[y][127]=99; }
    writes=0; out_of_bounds=0;
}
'''
DISPLAY_STUB = r'''
#define x0_time 64
#define y0_time 104
#define pi 3.14159265358979323846
static struct tm fixture_time;
static u32 fixture_second;
static u32 RTC_GetCounter(void) { return fixture_second; }
static struct tm *fixture_localtime(const time_t *seconds) { (void)seconds; return &fixture_time; }
#define localtime fixture_localtime
'''
DISPLAY_LAYOUT = r'''
static unsigned date_calls, clock_calls;
static int wrong_layout;
static void LCD_ShowString(u16 x,u16 y,const u8 *text,u16 fg,u16 bg,u8 size,u8 mode) {
    if(strchr((const char *)text,'/')) {
        date_calls++;
        if(x!=34 || y!=8 || size!=12 || strlen((const char *)text)!=10) wrong_layout=1;
    }
    if(strchr((const char *)text,':')) {
        clock_calls++;
        if(x!=32 || y!=26 || size!=16 || strlen((const char *)text)!=8) wrong_layout=1;
    }
    Raster_ShowString(x,y,text,fg,bg,size,mode);
}
'''
DISPLAY_TEST = r'''
static void fixture(int year,int month,int day,int hour,int minute,int second,u32 counter) {
    memset(&fixture_time,0,sizeof(fixture_time));
    fixture_time.tm_year=year-1900; fixture_time.tm_mon=month-1; fixture_time.tm_mday=day;
    fixture_time.tm_hour=hour; fixture_time.tm_min=minute; fixture_time.tm_sec=second;
    fixture_second=counter;
}
static void render(void) { Display_Time(); Display_Dial(); }
static int transition(int ah,int am,int as,int bh,int bm,int bs,int rollover) {
    u16 moving[160][128]; unsigned x,y;
    canvas(); Display_Reset(); fixture(2026,11,26,ah,am,as,100); render();
    fixture(2026,11,rollover?27:26,bh,bm,bs,101); render();
    CHECK(!out_of_bounds,"moving render left 128x160 framebuffer");
    memcpy(moving,fb,sizeof(fb));
    canvas(); Display_Reset(); render();
    CHECK(!out_of_bounds,"clean render left 128x160 framebuffer");
    for(y=0;y<160;y++) for(x=0;x<128;x++) if(moving[y][x]!=fb[y][x]) {
        fprintf(stderr,"dirty/clean mismatch (%u,%u) %02d:%02d:%02d -> %02d:%02d:%02d: %u != %u\n",x,y,ah,am,as,bh,bm,bs,moving[y][x],fb[y][x]); return 1;
    }
    return 0;
}
int main(int argc,char **argv) {
    int i,j; unsigned x,y; unsigned long before;
    CHECK(argc==2,"missing display case");
    CHECK(DIAL_HAND_SIZE==65 && sizeof(dialPrevious)==1057 && sizeof(dialNext)==1057,"hand masks must be packed 65x65 2bpp");
    if(!strcmp(argv[1],"packed_masks")) {
        struct { u8 before[8], layer[DIAL_HAND_BYTES], after[8]; } guarded;
        memset(&guarded,0xA5,sizeof(guarded)); memset(guarded.layer,0,sizeof(guarded.layer));
        for(i=0;i<65*65;i++) Dial_SetPixel(guarded.layer,i%65,i/65,(i%3)+1);
        for(i=0;i<65*65;i++) CHECK(Dial_GetPixel(guarded.layer,i)==(i%3)+1,"packed pixel corrupts neighbors");
        Dial_SetPixel(guarded.layer,-1,0,1); Dial_SetPixel(guarded.layer,0,-1,1);
        Dial_SetPixel(guarded.layer,65,0,1); Dial_SetPixel(guarded.layer,0,65,1);
        for(i=0;i<8;i++) CHECK(guarded.before[i]==0xA5 && guarded.after[i]==0xA5,"mask write exceeded buffer");
        for(i=0;i<65*65;i++) CHECK(Dial_GetPixel(guarded.layer,i)==(i%3)+1,"clipped pixel altered valid pixels");
    } else if(!strcmp(argv[1],"hand_geometry")) {
        for(i=0;i<360;i++) for(j=18;j<=30;j+=6) {
            int ex=32+(int)(j*sin(i*pi/180)), ey=32-(int)(j*cos(i*pi/180));
            memset(dialNext,0,sizeof(dialNext)); Dial_Hand(i*pi/180,j,3);
            CHECK(Dial_GetPixel(dialNext,32*65+32)==3,"hand misses center");
            CHECK(Dial_GetPixel(dialNext,ey*65+ex)==3,"hand misses endpoint");
            for(y=0;y<65;y++) for(x=0;x<65;x++) if(Dial_GetPixel(dialNext,y*65+x))
                CHECK(x>=2 && x<=62 && y>=2 && y<=62,"hand exceeds radius30 mask interior");
        }
    } else if(!strcmp(argv[1],"text_layout")) {
        canvas(); Display_Reset(); fixture(2026,11,26,23,59,59,100); render();
        CHECK(date_calls==1 && clock_calls==1 && !wrong_layout,"date/time positions, lengths, or font sizes differ");
        CHECK(!strcmp(buf,"23:59:59"),"time formatting differs");
        CHECK(!out_of_bounds,"text exceeds physical LCD");
    } else if(!strcmp(argv[1],"same_second")) {
        canvas(); Display_Reset(); fixture(2026,11,26,12,34,56,100); render();
        before=writes; CHECK(before>0,"first frame absent");
        for(i=0;i<100;i++) render();
        CHECK(writes==before,"same RTC second generated LCD writes");
    } else if(!strcmp(argv[1],"overlap")) {
        const int times[][6]={{0,0,0,0,0,1},{3,15,15,3,15,16},{6,30,30,6,30,31},{9,45,45,9,45,46},{12,0,0,12,0,1},{11,59,59,12,0,0}};
        for(i=0;i<6;i++) CHECK(!transition(times[i][0],times[i][1],times[i][2],times[i][3],times[i][4],times[i][5],0),"overlap leaves trails or erases another hand");
        for(i=0;i<60;i++) CHECK(!transition(0,0,i,0,0,(i+1)%60,0),"second hand overlap differs from fresh frame");
    } else if(!strcmp(argv[1],"minute_rollover")) {
        for(i=0;i<60;i++) CHECK(!transition(10,i,59,10,(i+1)%60,0,0),"minute rollover differs from fresh frame");
    } else if(!strcmp(argv[1],"hour12_rollover")) {
        CHECK(!transition(11,59,59,12,0,0,0),"12-hour rollover differs");
        CHECK(!transition(23,59,59,0,0,0,1),"midnight rollover differs");
        for(i=0;i<12;i++) CHECK(!transition(i,59,59,i+1,0,0,0),"hour rollover differs");
    } else if(!strcmp(argv[1],"date_rollover")) {
        u16 moving[160][128];
        const int dates[][6]={{2026,11,30,2026,12,1},{2026,12,31,2027,1,1},{2028,2,28,2028,2,29},{2028,2,29,2028,3,1}};
        for(i=0;i<4;i++) {
            canvas(); Display_Reset(); fixture(dates[i][0],dates[i][1],dates[i][2],23,59,59,100); render();
            fixture(dates[i][3],dates[i][4],dates[i][5],0,0,0,101); render(); memcpy(moving,fb,sizeof(fb));
            canvas(); Display_Reset(); render(); CHECK(!memcmp(moving,fb,sizeof(fb)),"date rollover differs from fresh render");
        }
    } else if(!strcmp(argv[1],"static_frame")) {
        u16 saved[160][128];
        canvas(); Display_Reset(); fixture(2026,11,26,0,0,0,100); render(); memcpy(saved,fb,sizeof(fb));
        CHECK(fb[54][64]==UI_BORDER && fb[154][64]==UI_BORDER,"dial radius50 center64,104 absent");
        for(i=1;i<=120;i++) { fixture(2026,11,26,i/60,(i*7)%60,i%60,100+i); render(); }
        for(y=50;y<160;y++) for(x=0;x<128;x++) if(x<32 || x>96 || y<72 || y>136)
            CHECK(fb[y][x]==saved[y][x],"hand updates damaged static dial/frame");
    } else if(!strcmp(argv[1],"reentry")) {
        u16 saved[160][128];
        canvas(); Display_Reset(); fixture(2026,11,26,12,34,56,100); render(); memcpy(saved,fb,sizeof(fb));
        canvas(); Display_Reset(); render(); CHECK(writes>0,"same-second page reentry did not repaint");
        CHECK(!memcmp(saved,fb,sizeof(fb)),"reentry framebuffer differs");
    } else if(!strcmp(argv[1],"screen_bounds")) {
        canvas(); Display_Reset();
        for(i=0;i<24;i++) for(j=0;j<60;j++) {
            fixture(2099,12,31,i,j,(i+j)%60,100+i*60+j); render();
        }
        CHECK(!out_of_bounds,"render exceeds physical 128x160 LCD");
        CHECK(fb[0][0]==99 && fb[159][127]==99,"display damaged outer frame");
    } else CHECK(0,"unknown display case");
    return 0;
}
'''

WAVE_STUB = r'''
static u32 runtime;
static unsigned lines, points, group_lines, group_points;
static u16 last_x0,last_y0,last_x1,last_y1;
static int wave_bad, wave_raster;
static u16 wave_fb[160][128];
void Raster_DrawLine(u16 x0,u16 y0,u16 x1,u16 y1,u16 color);
static void Sensor_DrawSoundIcon(void) {}
static void LCD_DrawLine(u16 x0,u16 y0,u16 x1,u16 y1,u16 color) {
    lines++;
    if(x0>=128 || x1>=128 || y0>=160 || y1>=160) wave_bad=1;
    if(color==UI_GROUP) {
        group_lines++; last_x0=x0; last_y0=y0; last_x1=x1; last_y1=y1;
        if(x0<10 || x1>117 || y0<8 || y0>80 || y1<8 || y1>80 || x1!=x0+1) wave_bad=1;
    }
    wave_raster=1; Raster_DrawLine(x0,y0,x1,y1,color); wave_raster=0;
}
static void LCD_DrawPoint(u16 x,u16 y,u16 color) {
    points++;
    if(x>=128 || y>=160) { wave_bad=1; return; }
    wave_fb[y][x]=color;
    if(!wave_raster && color==UI_GROUP) { group_points++; last_x0=last_x1=x; last_y0=last_y1=y; if(x<10 || x>117 || y<8 || y>80) wave_bad=1; }
}
'''
WAVE_TEST = r'''
int main(int argc,char **argv) {
    int i; unsigned before;
    CHECK(argc==2,"missing wave case");
    Sensor_Enter();
    if(!strcmp(argv[1],"no_origin")) {
        Show_Sensor(512); CHECK(group_points==1 && !group_lines,"first sample draws origin line");
        CHECK(last_x1==10 && last_y1>=8 && last_y1<=80,"first sample location differs");
        Show_Sensor(512); CHECK(group_lines==1 && last_x0==10 && last_x1==11,"second sample not connected to first");
    } else if(!strcmp(argv[1],"clamps")) {
        const u16 values[]={0,1,512,1022,1023,1024,4095,65535};
        for(i=0;i<8;i++) {
            Show_Sensor(values[i]);
            CHECK(last_y1==80-(unsigned)(values[i]>1023?1023:values[i])*72/1023,"wave clamp or scaling differs");
        }
        CHECK(last_y1==8,"high input not clamped at y8");
    } else if(!strcmp(argv[1],"wrap_no_connection")) {
        for(i=0;i<108;i++) Show_Sensor(i*9);
        CHECK(last_x1==117 && group_lines==107,"sweep width not x10..117");
        before=group_lines; Show_Sensor(1023);
        CHECK(group_lines==before && group_points==2 && last_x1==10,"wrap connects right edge to left edge");
        Show_Sensor(0); CHECK(group_lines==before+1 && last_x0==10 && last_x1==11,"postwrap connection missing");
    } else if(!strcmp(argv[1],"reentry_reset")) {
        for(i=0;i<37;i++) Show_Sensor(512);
        before=group_lines; runtime=3; Sensor_Enter(); Show_Sensor(0);
        CHECK(last_x1==10 && group_lines==before && group_points==2,"reentry connects stale point or misses x reset");
        CHECK(!sensorTextValid && sensorDrawTime==runtime-20,"entry state does not force fresh text/wave");
    } else if(!strcmp(argv[1],"separator_extremes")) {
        unsigned x;
        for(x=10;x<=117;x++) wave_fb[46][x]=UI_BORDER;
        for(i=0;i<1080;i++) {
            Show_Sensor(i%2 ? 1023 : 0);
            for(x=10;x<=117;x++) if(wave_fb[46][x]!=UI_BORDER) {
                fprintf(stderr,"separator overwritten at x=%u sample=%d\n",x,i); return 1;
            }
        }
    } else if(!strcmp(argv[1],"many_sweeps_bounds")) {
        for(i=0;i<10800;i++) Show_Sensor((u16)(i*997));
        CHECK(group_points==100 && group_lines==10700,"wrap cadence differs across repeated sweeps");
    } else CHECK(0,"unknown wave case");
    CHECK(!wave_bad,"wave drawing escapes bounds or joins wrap/origin");
    return 0;
}
'''


def run(project, gcc):
    names = ['led.c', 'led.h', 'rtc.c', 'lcd.c', 'xinlv.c', 'timer.c']
    raw = {name: (project / 'user/api' / name).read_bytes() for name in names}
    source = {name: data.decode('gbk').replace('\r\n', '\n').replace('\r', '') for name, data in raw.items()}
    fn = lambda name, symbol: function(source[name], symbol, 'user/api/' + name)
    macro = re.search(r'(?m)^#define\s+HEART_BEEP_MS\s+(\d+)', source['led.h'])
    if not macro:
        raise ValueError('HEART_BEEP_MS missing')
    sound_state = '\n'.join(re.findall(r'(?m)^static volatile u8 heartSound\w+\s*=[^;]*;', source['led.c']))
    sound = COMMON + SOUND_STUB + '\n#define HEART_BEEP_MS ' + macro[1] + '\n' + sound_state
    for symbol in ['HeartSound_SetPage', 'HeartSound_Toggle', 'HeartSound_IsMuted', 'HeartSound_OnBeat', 'HeartSound_Tick2ms']:
        sound += fn('led.c', symbol)
    timer = source['timer.c']
    sound += timer[timer.index('volatile int BPM'):timer.index('void TIM3_Int_Init')]
    sound += fn('timer.c', 'TIM3_IRQHandler') + SOUND_TEST
    rtc = source['rtc.c']
    match = re.search(r'enum\s*\{\s*DIAL_HAND_SIZE\b', rtc)
    if not match:
        raise ValueError('RTC packed hand helper block absent')
    display = COMMON + LCD_STUB + DISPLAY_STUB
    display += fn('lcd.c', 'LCD_ShowString').replace('LCD_ShowString', 'Raster_ShowString') + DISPLAY_LAYOUT
    display += fn('lcd.c', 'LcdDraw_Circle')
    display += rtc[match.start():] + DISPLAY_TEST
    wave = source['xinlv.c']
    wave_state = wave[wave.index('static u16 sensorX'):wave.index('void Sensor_DrawSoundIcon')]
    wave = COMMON + WAVE_STUB + fn('lcd.c', 'LCD_DrawLine').replace('LCD_DrawLine', 'Raster_DrawLine') + wave_state + fn('xinlv.c', 'Sensor_Enter') + fn('xinlv.c', 'Show_Sensor') + WAVE_TEST
    groups = [
        ('sound', sound, ['default_offpage', 'duration80ms', 'mute_immediate', 'unmute_nextbeat', 'leave_reenter', 'repeated_beats', 'interrupt_mask', 'isr_firstbeat', 'isr_beat_and_duration', 'isr_no_pending']),
        ('display', display, ['packed_masks', 'hand_geometry', 'text_layout', 'same_second', 'overlap', 'minute_rollover', 'hour12_rollover', 'date_rollover', 'static_frame', 'reentry', 'screen_bounds']),
        ('wave', wave, ['no_origin', 'clamps', 'wrap_no_connection', 'reentry_reset', 'separator_extremes', 'many_sweeps_bounds']),
    ]
    passed = failed = 0
    results, commands = [], []
    with tempfile.TemporaryDirectory(prefix='test3_regression_') as temp:
        build = Path(temp)
        for name, code, cases in groups:
            cfile, exe = build / (name+'.c'), build / (name+'.exe')
            cfile.write_text(code, encoding='utf-8')
            command = [str(gcc), '-std=c99', '-O2', '-Wall', '-Wextra', '-Werror=implicit-function-declaration', str(cfile), '-o', str(exe), '-lm']
            commands.append(command)
            result = subprocess.run(command, capture_output=True, text=True, errors='replace', timeout=30)
            if result.returncode:
                failed += len(cases)
                results.extend({'name': name+'.'+case, 'passed': False, 'detail': result.stdout+result.stderr} for case in cases)
                print(f'FAIL {name}.compile\n{result.stdout}{result.stderr}')
                continue
            print(f'COMPILE {name}: actual firmware C, MinGW GCC -std=c99 -O2')
            for case in cases:
                try:
                    result = subprocess.run([str(exe), case], capture_output=True, text=True, errors='replace', timeout=15)
                    ok, detail = result.returncode == 0, result.stdout + result.stderr
                except subprocess.TimeoutExpired:
                    ok, detail = False, 'timeout after 15 seconds'
                passed += ok
                failed += not ok
                results.append({'name': name+'.'+case, 'passed': ok, 'detail': detail.strip()})
                print(f'{"PASS" if ok else "FAIL"} {name}.{case}' + (': '+detail.strip() if detail.strip() else ''))
    unchanged = all((project / 'user/api' / name).read_bytes() == data for name, data in raw.items())
    passed += unchanged
    failed += not unchanged
    print(f'{"PASS" if unchanged else "FAIL"} source.unchanged_during_run')
    for name, data in raw.items():
        print(f'SHA256 user/api/{name} {hashlib.sha256(data).hexdigest()}')
    print(f'RESULT {project.name}: {passed} passed, {failed} failed')
    results.append({'name': 'source.unchanged_during_run', 'passed': unchanged, 'detail': ''})
    evidence = {'project': str(project), 'gcc': str(gcc), 'encoding': 'GBK',
                'source_sha256': {'user/api/'+name: hashlib.sha256(data).hexdigest() for name, data in raw.items()},
                'compile_commands': commands, 'results': results, 'passed': passed, 'failed': failed}
    evidence_path = HERE / 'test3_results.json'
    evidence_path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Evidence:', evidence_path)
    return bool(failed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=HERE.parent, help='firmware root; relative paths use cwd, default: script parent project')
    parser.add_argument('--gcc', type=Path, default=GCC, help='GCC executable path; default: gcc on PATH; relative paths use cwd')
    args = parser.parse_args()
    if args.gcc is None:
        parser.error('gcc not found on PATH; pass --gcc /path/to/gcc')
    try:
        sys.exit(run(args.project.resolve(), args.gcc.resolve()))
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print('ERROR:', exc, file=sys.stderr)
        sys.exit(2)

#!/usr/bin/env python3
"""Exercise the actual GBK heart-page C, LCD renderers and real icons with host GCC.

Run from any directory: python <project>/checks/test_sensor_messages.py
Project defaults to this script's parent project; GCC comes from PATH or --gcc.
--preview saves a five-panel actual-C simulation, not a photograph of hardware.
"""
import argparse
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
LABELS = ('有点激动', '你个健人', '有点心动', '有点思乐')


def function(text, name):
    match = re.search(r'(?m)^(?:void|static\s+\w+)\s+' + name + r'\([^;]*?\)\s*\{', text)
    if not match:
        raise ValueError('Function missing: ' + name)
    end, depth = match.end(), 1
    while depth:
        if end >= len(text):
            raise ValueError('Unclosed function: ' + name)
        depth += (text[end] == '{') - (text[end] == '}')
        end += 1
    return text[match.start():end] + '\n'


def c_bytes(text):
    return '"' + ''.join('\\x%02X' % byte for byte in text.encode('gbk')) + '"'


def portable_c(text):
    text = re.sub(r'/\*.*?\*/|//[^\n]*', '', text, flags=re.S)
    return re.sub(r'"(?:\\.|[^"\\])*"',
                  lambda m: c_bytes(m[0][1:-1]) if any(ord(c) > 127 for c in m[0]) else m[0], text)


STUB = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
#define CHECK(c,m) do { if(!(c)) { fprintf(stderr,"line %d: %s\n",__LINE__,m); exit(1); } } while(0)
#define RCC_APB1Periph_TIM3 0
#define ENABLE 1
#define LCD_W 128
#define LCD_H 160
static int BPM, IBI=600, Signal=512, muted;
static u32 runtime;
static u16 fb[160][128], panels[5][160][128];
static unsigned px,py,ax0,ax1,ay1,label_calls,red_calls,draw_calls,wave_calls;
static unsigned wave_monitor, label_monitor, label_x, label_y;
static int HeartSound_IsMuted(void) { return muted; }
static void Adc_Init(void) {}
static void TIM3_Int_Init(int a,int b) { (void)a;(void)b; }
static void RCC_APB1PeriphClockCmd(int a,int b) { (void)a;(void)b; }
static void LCD_DrawPoint(u16 x,u16 y,u16 color) {
    CHECK(x<128 && y<160,"pixel outside screen");
    CHECK(!wave_monitor || y<46,"wave write reached separator/text, even if restored later");
    CHECK(!label_monitor || (x>=label_x && x<label_x+64 && y>=label_y && y<label_y+16),
          "status renderer wrote outside its complete 64x16 rectangle");
    fb[y][x]=color;draw_calls++;
}
static void LCD_Address_Set(u16 x,u16 y,u16 x1,u16 y1) {
    CHECK(x<=x1 && y<=y1 && x1<128 && y1<160,"invalid address window");
    CHECK(!wave_monitor || y1<46,"wave address window reached y>=46");
    ax0=px=x;py=y;ax1=x1;ay1=y1;
}
static void LCD_WR_DATA(u16 color) {
    CHECK(py<=ay1,"too many pixels in address window");LCD_DrawPoint(px,py,color);
    if(++px>ax1) {px=ax0;py++;}
}
void Show_Sensor(u16 signal);
void LCD_ShowChinese(u16 x,u16 y,u8 *s,u16 fc,u16 bc,u8 sizey,u8 mode);
void LCD_ShowChinese12x12(u16 x,u16 y,u8 *s,u16 fc,u16 bc,u8 sizey,u8 mode);
void LCD_ShowChinese16x16(u16 x,u16 y,u8 *s,u16 fc,u16 bc,u8 sizey,u8 mode);
void LCD_ShowChar(u16 x,u16 y,u8 num,u16 fc,u16 bc,u8 sizey,u8 mode);
void LCD_ShowString(u16 x,u16 y,const u8 *s,u16 fc,u16 bc,u8 sizey,u8 mode);
'''
WRAPPERS = r'''
/* Record calls, but execute the firmware's Chinese dispatcher and 16px renderer. */
void LCD_ShowChinese(u16 x,u16 y,u8 *s,u16 fc,u16 bc,u8 sizey,u8 mode) {
    unsigned i,is_label=0;
    for(i=0;i<4;i++) if(!strcmp((char*)s,(char*)labels[i])) {
        CHECK(i==label_calls,"status order/text changed");
        CHECK(x==10 && y==52+16*i && sizey==16,"status must be 16px at x10/y52,68,84,100");
        CHECK(x+64<=125 && y>46 && y+16<=120,"status rectangle overlaps frame/numbers");
        CHECK(fc==RED || fc==UI_TEXT,"unexpected status color");
        CHECK(bc==UI_BACKGROUND && mode==0,"status must restore UI_TEXT/background");
        if(fc==RED) red_calls++;
        label_calls++;is_label=1;label_monitor=1;label_x=x;label_y=y;break;
    }
    if(!is_label) CHECK(y==120 || y==140,"unexpected Chinese text outside number rows");
    Raster_ShowChinese(x,y,s,fc,bc,sizey,mode);
    label_monitor=0;
}
void Show_Sensor(u16 signal) {
    wave_monitor=1;wave_calls++;Actual_Show_Sensor(signal);wave_monitor=0;
}
'''
TEST = r'''
static u16 frame_baseline[160][128];
static void canvas(void) { LCD_DrawUiFrame(); memcpy(frame_baseline,fb,sizeof(fb)); }
static void check_labels(int selected) {
    unsigned label,glyph,k,row,col,found,ink;
    for(label=0;label<4;label++) for(glyph=0;glyph<4;glyph++) {
        const u8 *mask=NULL;
        found=ink=0;
        for(k=0;k<sizeof(tfont16)/sizeof(tfont16[0]);k++) {
            if(memcmp(tfont16[k].Index,labels[label]+2*glyph,2)) continue;
            if(mask) CHECK(!memcmp(mask,tfont16[k].Msk,32),"duplicate key has inconsistent glyph");
            mask=tfont16[k].Msk;found++;
        }
        /* The existing font contains duplicate identical 心 keys. */
        CHECK(found>=1,"status glyph missing from actual 16px font");
        for(row=0;row<16;row++) for(col=0;col<16;col++) {
            unsigned set=!!(mask[row*2+col/8]&(1<<(col%8)));
            u16 color=set ? (selected==(int)label+1?RED:UI_TEXT) : UI_BACKGROUND;
            ink+=set;
            CHECK(fb[52+label*16+row][10+glyph*16+col]==color,
                  "complete 16px glyph mismatch/stale highlight/UI_TEXT not restored");
        }
        CHECK(ink>0,"status glyph unexpectedly blank");
    }
}
static void check_icon(void) {
    unsigned x,y,ink=0;const u8 *icon=muted?volume_mute:volume_on;
    for(y=0;y<16;y++) for(x=0;x<16;x++) {
        unsigned set=!!(icon[(16*y+x)/8]&(0x80>>((16*y+x)%8)));
        ink+=set;CHECK(fb[140+y][106+x]==(set?UI_TEXT:UI_BACKGROUND),"actual sound icon pixels differ");
    }
    CHECK(ink>0,"real sound icon must not be all zero");
}
static void check_frame(void) {
    unsigned x,y;
    /* Preserve the actual C frame, including its existing endpoint rasterization. */
    for(x=0;x<128;x++) CHECK(fb[46][x]==frame_baseline[46][x] && fb[137][x]==frame_baseline[137][x],"separator overwritten");
    for(x=0;x<128;x++) CHECK(fb[2][x]==frame_baseline[2][x] && fb[157][x]==frame_baseline[157][x],"horizontal frame overwritten");
    for(y=0;y<160;y++) CHECK(fb[y][2]==frame_baseline[y][2] && fb[y][125]==frame_baseline[y][125],"vertical frame overwritten");
    check_icon();
}
static void check_state(int bpm,int selected) {
    unsigned calls,waves;
    BPM=bpm;label_calls=red_calls=0;Sensor();
    CHECK(label_calls==4,"four labels must remain visible");
    CHECK(red_calls==(selected?1u:0u),"selected label count differs");
    check_labels(selected);check_frame();
    calls=draw_calls;waves=wave_calls;label_calls=0;Sensor();
    CHECK(!label_calls && calls==draw_calls && waves==wave_calls,"unchanged values should not redraw before20ms");
}
static void check_timing(void) {
    unsigned calls=draw_calls,waves=wave_calls;u16 x=sensorX;
    runtime+=19;label_calls=0;Sensor();
    CHECK(draw_calls==calls && wave_calls==waves && sensorX==x,"wave refreshed before20ms");
    runtime++;Sensor();
    CHECK(wave_calls==waves+1 && sensorX==(x==117?10:x+1),"wave did not refresh at20ms");
    CHECK(!label_calls,"20ms wave refresh redrew cached text");check_labels(2);check_frame();
    calls=draw_calls;runtime+=19;Sensor();CHECK(draw_calls==calls,"next refresh occurred before20ms");
    runtime++;Sensor();CHECK(wave_calls==waves+2,"second20ms refresh absent");
    runtime=0xfffffff5u;Sensor_Enter();label_calls=red_calls=0;Sensor();
    waves=wave_calls;runtime+=19;Sensor();CHECK(wave_calls==waves,"u32 wrap refreshed early");
    runtime++;Sensor();CHECK(wave_calls==waves+1,"u32 wrap lost20ms refresh");
}
int main(int argc,char **argv) {
    const int values[]={-1,0,1,30,31,56,57,130,131,130,57,56,31,30,1,0,-1,32767,0};
    const int states[]={0,4,4,4,3,3,2,2,1,2,2,3,3,4,4,4,0,1,4};
    const int preview_values[]={131,57,31,0,-1},preview_states[]={1,2,3,4,0};
    unsigned i,j,x,y;FILE *out;
    canvas();Sensor_Enter();
    for(i=0;i<sizeof(values)/sizeof(values[0]);i++) check_state(values[i],states[i]);
    for(i=0;i<5;i++) {
        muted=i%2;canvas();Sensor_Enter();check_state(preview_values[i],preview_states[i]);
        for(j=0;j<216;j++) {
            runtime+=20;Signal=j%2?1023:0;label_calls=0;Sensor();
            CHECK(!label_calls,"wave unexpectedly invalidated label cache");check_labels(preview_states[i]);check_frame();
        }
        /* A final full sweep leaves a readable actual-C pulse trace for preview. */
        for(j=0;j<108;j++) {
            static const u16 pulse[]={498,498,510,550,630,730,850,930,850,700,580,500,450,420,440,470,490,498};
            runtime+=20;Signal=pulse[j%18];label_calls=0;Sensor();
            CHECK(!label_calls,"preview wave redrew cached status");check_labels(preview_states[i]);check_frame();
        }
        memcpy(panels[i],fb,sizeof(fb));
    }
    IBI++;check_state(-1,0);
    canvas();Sensor_Enter();check_state(75,2);check_timing();
    if(argc==2) {
        out=fopen(argv[1],"wb");CHECK(out!=NULL,"cannot write preview");
        fprintf(out,"P6\n640 160\n255\n");
        for(y=0;y<160;y++) for(i=0;i<5;i++) for(x=0;x<128;x++) {
            u16 c=panels[i][y][x];fputc(((c>>11)&31)*255/31,out);
            fputc(((c>>5)&63)*255/63,out);fputc((c&31)*255/31,out);
        }
        CHECK(fclose(out)==0,"cannot finish preview");
    }
    puts("PASS:19 boundaries/transitions;5 reentries;IBI/cache;20ms/u32 wrap;actual LCD renderers/icons;all16px glyph pixels;wave write monitor;screen/separator bounds");
    return 0;
}
'''


def save_png(ppm, destination):
    magic, dimensions, maximum, pixels = ppm.read_bytes().split(b'\n', 3)
    width, height = map(int, dimensions.split())
    assert magic == b'P6' and maximum == b'255' and len(pixels) == width * height * 3
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xffffffff)
    rows = b''.join(b'\0' + pixels[y*width*3:(y+1)*width*3] for y in range(height))
    destination.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                            + chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


def run(project, gcc, preview):
    source = (project / 'user/api/xinlv.c').read_bytes().decode('gbk')
    font = (project / 'user/api/lcdfont.h').read_bytes().decode('gbk')
    lcd = (project / 'user/api/lcd.c').read_bytes().decode('gbk')
    header = (project / 'user/api/lcd.h').read_bytes().decode('gbk')
    icons = (project / 'user/api/sound_icons.h').read_bytes().decode('gbk')
    colors = '\n'.join(re.findall(r'^#define\s+(?:UI_\w+|RED)\s+0[xX][0-9A-Fa-f]+', header, re.M))
    labels = 'static const unsigned char *labels[]={' + ','.join(c_bytes(label) for label in LABELS) + '};\n'
    source = re.sub(r'^#include[^\n]*', '', source, flags=re.M)
    # Only wrap dispatch/call recording; every glyph is drawn by actual firmware C.
    renderers = ''
    for name in ('LCD_Fill', 'LCD_DrawLine', 'LCD_DrawRectangle', 'LCD_DrawUiFrame',
                 'LCD_ShowChinese12x12', 'LCD_ShowChinese16x16', 'LCD_ShowChinese',
                 'LCD_ShowChar', 'LCD_ShowString'):
        body = function(lcd, name)
        if name == 'LCD_ShowChinese':
            body = body.replace('void LCD_ShowChinese(', 'void Raster_ShowChinese(', 1)
        renderers += portable_c(body)
    source = source.replace('void Show_Sensor(', 'void Actual_Show_Sensor(', 1)
    code = colors + '\n' + portable_c(font) + '\n' + labels + STUB + portable_c(icons)
    code += renderers + portable_c(source) + WRAPPERS + TEST
    with tempfile.TemporaryDirectory(prefix='sensor_messages_') as directory:
        build = Path(directory)
        cfile, exe = build / 'messages.c', build / 'messages.exe'
        cfile.write_text(code, encoding='utf-8')
        subprocess.run([str(gcc), '-std=c99', '-O2', '-Wall', '-Wextra', '-Werror=implicit-function-declaration',
                        str(cfile), '-o', str(exe)], check=True, capture_output=True, text=True)
        ppm = build / 'messages.ppm'
        subprocess.run([str(exe)] + ([str(ppm)] if preview else []), check=True, timeout=30)
        if preview:
            destination = HERE / 'sensor_messages_preview.png'
            save_png(ppm, destination)
            print('Preview (actual C simulation, NOT hardware):', destination)
            print('Panels left to right: BPM131/57/31/0/-1; selected1/2/3/4/none')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', type=Path, default=HERE.parent)
    parser.add_argument('--gcc', default=shutil.which('gcc'))
    parser.add_argument('--preview', action='store_true', help='save five actual-C simulation panels as PNG (not hardware)')
    args = parser.parse_args()
    if not args.gcc:
        parser.error('GCC not found on PATH; pass --gcc <compiler>')
    try:
        run(args.project.resolve(), args.gcc, args.preview)
    except subprocess.CalledProcessError as exc:
        print(exc.stderr or str(exc))
        raise SystemExit(1)

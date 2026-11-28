#!/usr/bin/env python3
"""test4 actual-C regression: stdlib Python + existing MinGW GCC, no product edits.

Run from any cwd: python /path/to/TEST2/checks/test4_regression.py
Explicit relative --project and --gcc paths are resolved from the caller's cwd.
Imports unchanged clock cases from inherited test3_regression.py read-only.
Builds C in a temporary directory; writes test4_results.json beside this script.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import struct
import zlib

HERE = Path(__file__).resolve().parent
GCC = shutil.which('gcc')
spec = importlib.util.spec_from_file_location('test3_base', HERE / 'test3_regression.py')
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
COMMON = base.COMMON + '\n#define UI_STEPS 6\n'

SOUND_STUB = r'''
static int beep, rises, falls;
static unsigned tick_index, rise_tick[1024];
static u32 primask;
static u32 __get_PRIMASK(void) { return primask; }
static void __disable_irq(void) { primask=1; }
static void __set_PRIMASK(u32 value) { primask=value; }
static void set_beep(int value) {
    value=!!value;
    if(value && !beep) { if(rises<1024) rise_tick[rises]=tick_index; rises++; }
    if(!value && beep) falls++;
    beep=value;
}
#define BEEP(x) set_beep(x)
#define TIM3 3
#define TIM_IT_Update 1
#define ADC1 1
#define RESET 0
static int pending=1, cleared, adc;
static int TIM_GetITStatus(int t,int f) { (void)t;(void)f;return pending; }
static void TIM_ClearITPendingBit(int t,int f) { (void)t;(void)f;pending=0;cleared++; }
static u16 ADC_GetConversionValue(int id) { (void)id; return adc; }
'''
SOUND_TEST = r'''
static void tick(void) { tick_index++; HeartSound_Tick2ms(); }
static void irq_tick(void) { tick_index++; pending=1;TIM3_IRQHandler(); }
static int expected_intro(unsigned elapsed) { return elapsed<300 && (elapsed/50)%2==0; }
static int check_intro(int with_beats,int via_isr) {
    unsigned t;
    CHECK(heartSoundIntroTicks==300 && beep,"entry did not begin intro at time zero");
    for(t=1;t<=300;t++) {
        if(via_isr) irq_tick(); else tick();
        if(beep!=expected_intro(t)) {
            fprintf(stderr,"intro level at %ums = %d expected %d remaining=%u\n",2*t,beep,expected_intro(t),heartSoundIntroTicks);return 1;
        }
        CHECK(heartSoundIntroTicks==300-t,"intro counter not decremented exactly once");
        if(with_beats && t<300) {
            int previous=beep;HeartSound_OnBeat();
            CHECK(beep==previous && !heartSoundTicks,"heartbeat interrupted intro including final silent gap");
        }
    }
    CHECK(rises==3 && falls==3,"intro did not have exactly three sound pulses");
    CHECK(rise_tick[0]==0 && rise_tick[1]==100 && rise_tick[2]==200,"intro starts not exactly 0/200/400ms");
    CHECK(!beep && !heartSoundTicks && !heartSoundIntroTicks,"intro did not finish silent after600ms");
    return 0;
}
static void finish_intro(void) { while(heartSoundIntroTicks) tick(); }
int main(int argc,char **argv) {
    unsigned i;
    CHECK(argc==2,"missing sound case");
    if(!strcmp(argv[1],"default_offpage")) {
        CHECK(!beep && !heartSoundPage && !heartSoundTicks && !heartSoundIntroTicks && !HeartSound_IsMuted(),"initial state differs");
        for(i=0;i<1000;i++) { HeartSound_OnBeat();tick(); }
        CHECK(!beep && !rises && !heartSoundIntroTicks && !heartSoundTicks,"offpage event sounded");
    } else if(!strcmp(argv[1],"intro_exact600ms")) {
        HeartSound_SetPage(1);CHECK(!check_intro(0,0),"intro cadence differs");
        for(i=0;i<1000;i++) tick();CHECK(rises==3 && !beep,"finished intro replayed");
    } else if(!strcmp(argv[1],"intro_suppresses_beats")) {
        HeartSound_SetPage(1);HeartSound_OnBeat();CHECK(!heartSoundTicks,"beat queued at intro start");
        CHECK(!check_intro(1,0),"intro was interrupted");
        for(i=0;i<100;i++) tick();CHECK(!beep && rises==3,"intro queued heartbeat for later");
    } else if(!strcmp(argv[1],"intro_actual_isr")) {
        HeartSound_SetPage(1);adc=0;CHECK(!check_intro(0,1),"ISR intro timing differs");
        CHECK(cleared==300 && sampleCounter==600,"ISR cadence not2ms");
    } else if(!strcmp(argv[1],"active_entry_no_restart")) {
        HeartSound_SetPage(1);for(i=0;i<73;i++) tick();
        HeartSound_SetPage(1);CHECK(heartSoundIntroTicks==227 && !beep,"repeated active entry reset/interrupted intro");
        finish_intro();CHECK(rises==3 && !beep,"active SetPage added extra intro");
        HeartSound_SetPage(1);CHECK(!heartSoundIntroTicks && !beep,"active entry started another intro");
    } else if(!strcmp(argv[1],"mute_cancels_intro")) {
        HeartSound_SetPage(1);for(i=0;i<13;i++) tick();HeartSound_Toggle();
        CHECK(HeartSound_IsMuted() && !beep && !heartSoundIntroTicks && !heartSoundTicks,"mute did not cancel both counters immediately");
        for(i=0;i<500;i++) { HeartSound_OnBeat();tick(); }CHECK(rises==1 && !beep,"muted sound restarted");
    } else if(!strcmp(argv[1],"exit_cancels_intro")) {
        HeartSound_SetPage(1);for(i=0;i<213;i++) tick();HeartSound_SetPage(0);
        CHECK(!beep && !heartSoundIntroTicks && !heartSoundTicks,"page exit did not cancel intro immediately");
        for(i=0;i<500;i++) { HeartSound_OnBeat();tick(); }CHECK(rises==3 && !beep,"offpage intro restarted");
    } else if(!strcmp(argv[1],"unmute_restarts_intro")) {
        HeartSound_SetPage(1);for(i=0;i<55;i++) tick();HeartSound_Toggle();
        rises=falls=0;tick_index=0;HeartSound_Toggle();
        CHECK(!HeartSound_IsMuted(),"toggle did not unmute");CHECK(!check_intro(1,0),"unmute cadence differs");
    } else if(!strcmp(argv[1],"rapid_toggles")) {
        HeartSound_SetPage(1);
        for(i=0;i<20;i++) {
            tick();HeartSound_Toggle();CHECK(!beep && !heartSoundIntroTicks,"rapid mute failed");
            HeartSound_Toggle();CHECK(beep && heartSoundIntroTicks==300 && !heartSoundTicks,"rapid unmute failed to restart");
        }
        rises=1;falls=0;tick_index=0;rise_tick[0]=0;CHECK(!check_intro(1,0),"last rapid-toggle intro differs");
    } else if(!strcmp(argv[1],"muted_page_entry")) {
        HeartSound_Toggle();HeartSound_SetPage(1);CHECK(HeartSound_IsMuted() && !beep && !heartSoundIntroTicks,"muted page entry started intro");
        HeartSound_SetPage(0);HeartSound_Toggle();CHECK(!HeartSound_IsMuted() && !beep && !heartSoundIntroTicks,"offpage unmute sounded");
        rises=falls=0;tick_index=0;HeartSound_SetPage(1);CHECK(!check_intro(0,0),"fresh unmuted entry absent");
    } else if(!strcmp(argv[1],"regular80ms_after_intro")) {
        HeartSound_SetPage(1);finish_intro();HeartSound_OnBeat();
        CHECK(beep && heartSoundTicks==40 && !heartSoundIntroTicks,"postintro beat did not start80ms");
        for(i=1;i<40;i++) { tick();CHECK(beep,"heartbeat stopped early"); }
        tick();CHECK(!beep && !heartSoundTicks && rises==4,"heartbeat exceeded80ms");
    } else if(!strcmp(argv[1],"mute_exit_normalbeat")) {
        HeartSound_SetPage(1);finish_intro();HeartSound_OnBeat();HeartSound_Toggle();
        CHECK(!beep && !heartSoundTicks && !heartSoundIntroTicks,"mute did not stop normal beat");
        HeartSound_Toggle();finish_intro();HeartSound_OnBeat();HeartSound_SetPage(0);
        CHECK(!beep && !heartSoundTicks && !heartSoundIntroTicks,"exit did not stop normal beat");
    } else if(!strcmp(argv[1],"isr_qualified_beat")) {
        HeartSound_SetPage(1);finish_intro();firstBeat=false;secondBeat=true;sampleCounter=600;lastBeatTime=0;Pulse=false;adc=2800;
        irq_tick();CHECK(beep && heartSoundTicks==40 && QS,"qualified ISR beat did not start80ms");adc=0;
        for(i=0;i<39;i++) { irq_tick();CHECK(beep,"ISR pulse ended early"); }
        irq_tick();CHECK(!beep && !heartSoundTicks,"ISR pulse exceeded80ms");
    } else if(!strcmp(argv[1],"isr_firstbeat_and_spurious")) {
        HeartSound_SetPage(1);finish_intro();rises=falls=0;sampleCounter=600;adc=2800;pending=1;
        TIM3_IRQHandler();CHECK(cleared==1 && !pending && !firstBeat && secondBeat && !rises && !QS,"unreliable firstbeat or IRQ cleanup differs");
        HeartSound_SetPage(0);HeartSound_SetPage(1);pending=0;TIM3_IRQHandler();
        CHECK(heartSoundIntroTicks==300,"spurious ISR decremented intro");
    } else if(!strcmp(argv[1],"interrupt_mask")) {
        primask=1;HeartSound_SetPage(1);CHECK(primask==1,"SetPage enabled disabled IRQs");HeartSound_Toggle();CHECK(primask==1,"Toggle enabled disabled IRQs");
        primask=0;HeartSound_SetPage(0);CHECK(!primask,"SetPage left IRQs disabled");HeartSound_Toggle();CHECK(!primask,"Toggle left IRQs disabled");
    } else CHECK(0,"unknown sound case");
    return 0;
}
'''

WAVE_STUB = r'''
static u32 runtime;
static u16 fb[160][128], expected[160][128];
static unsigned out_of_bounds, forbidden_writes, writes, address_calls, data_writes;
static unsigned wave_monitor=1;
static u16 address_x0,address_y0,address_x1,address_y1,address_x,address_y;
static void Sensor_DrawSoundIcon(void) {}
static void LCD_DrawPoint(u16 x,u16 y,u16 color) {
    writes++;
    if(wave_monitor && y>=46) forbidden_writes++;
    CHECK(!wave_monitor || y<46,"wave wrote y>=46, even if later restored");
    if(x>=128 || y>=160) { out_of_bounds++;return; }fb[y][x]=color;
}
static void LCD_Address_Set(u16 x0,u16 y0,u16 x1,u16 y1) {
    CHECK(!wave_monitor || y1<46,"wave address window reached y>=46");
    address_calls++;address_x0=x0;address_y0=y0;address_x1=x1;address_y1=y1;address_x=x0;address_y=y0;
    if(x0>x1 || y0>y1 || x1>=128 || y1>=160) out_of_bounds++;
}
static void LCD_WR_DATA(u16 color) {
    CHECK(address_y<=address_y1,"wave exceeded clear address window");
    data_writes++;LCD_DrawPoint(address_x,address_y,color);
    if(++address_x>address_x1) {address_x=address_x0;address_y++;}
}
static void canvas(void) {
    unsigned x,y;for(y=0;y<160;y++) for(x=0;x<128;x++) fb[y][x]=UI_BACKGROUND;
    for(x=2;x<=125;x++) fb[2][x]=fb[157][x]=UI_BORDER;
    for(y=2;y<=157;y++) fb[y][2]=fb[y][125]=UI_BORDER;
    for(x=10;x<=117;x++) fb[46][x]=fb[137][x]=UI_BORDER;
    memcpy(expected,fb,sizeof(fb));out_of_bounds=forbidden_writes=writes=address_calls=data_writes=0;
}
'''
WAVE_TEST = r'''
/* Independent reference: a full blue-only canvas plus square orange overlay.
   Adjacent-column line raster uses nearest rational interpolation on the major
   axis, rather than the product's error-accumulation Bresenham implementation. */
static u16 blue[160][128];
static int ref_x=10,ref_y,ref_previous;
static unsigned sample_number;
static void ref_begin(void) { canvas();memcpy(blue,fb,sizeof(fb));ref_x=10;ref_y=0;ref_previous=0;sample_number=0;Sensor_Enter(); }
static void ref_point(int x,int y) {
    if(x>=10 && x<=117 && y>=3 && y<=45) blue[y][x]=UI_GROUP;
}
static void ref_line(int x0,int y0,int x1,int y1) {
    int dx=abs(x1-x0),dy=abs(y1-y0),major=dx>dy?dx:dy;
    int sx=x1>=x0?1:-1,sy=y1>=y0?1:-1,k;
    if(!major) {ref_point(x0,y0);return;}
    for(k=0;k<=major;k++) {
        int x=x0+sx*((2*dx*k+major)/(2*major));
        int y=y0+sy*((2*dy*k+major)/(2*major));
        ref_point(x,y);
    }
}
static int check_frame(int cx,int cy) {
    unsigned x,y,orange=0;
    for(y=0;y<160;y++) for(x=0;x<128;x++) {
        u16 color=expected[y][x];
        if(fb[y][x]==UI_STEPS) orange++;
        if(fb[y][x]!=color) {
            fprintf(stderr,"sample%u tip(%d,%d) frame mismatch(%u,%u): got%u expected%u\n",sample_number,cx,cy,x,y,fb[y][x],color);return 1;
        }
    }
    CHECK(orange==9,"tip is not exactly nine orange pixels");CHECK(!out_of_bounds,"wave writes outside128x160");
    return 0;
}
static int sample(u16 signal) {
    unsigned y,x;u16 clipped=signal>1023?1023:signal;
    int cy=44-(u32)clipped*36/1023,cx=ref_x;
    unsigned before_address=address_calls,before_data=data_writes;
    for(y=3;y<=45;y++) blue[y][cx]=UI_BACKGROUND;
    if(ref_previous) ref_line(cx-1,ref_y,cx,cy);else ref_point(cx,cy);
    memcpy(expected,blue,sizeof(expected));
    for(y=cy-1;y<=(unsigned)(cy+1);y++) for(x=cx-1;x<=(unsigned)(cx+1);x++) expected[y][x]=UI_STEPS;
    Show_Sensor(signal);sample_number++;
    CHECK(address_calls==before_address+1 && data_writes==before_data+43,"sweep must clear one43pixel column using address window");
    CHECK(address_y0==3 && address_y1==45 && address_x0==cx && address_x1==cx,"sweep clear rectangle differs");
    CHECK(cy>=8 && cy<=44 && cy-1>=3 && cy+1<46,"orange tip outer edge reached separator");
    CHECK(!check_frame(cx,cy),"wave history/tip differs from independent frame");
    ref_y=cy;ref_previous=1;if(++ref_x>117) {ref_x=10;ref_previous=0;}
    return 0;
}
int main(int argc,char **argv) {
    unsigned i,x,y;
    CHECK(argc>=2,"missing wave case");ref_begin();
    CHECK(sizeof(sensorHistory)==648,"history not108x6 packed bits");
    if(!strcmp(argv[1],"first_sample_and_clamp")) {
        const u16 values[]={0,1023,1024,65535,512,1,1022};
        for(i=0;i<7;i++) CHECK(!sample(values[i]),"first/clamped sample differs");
    } else if(!strcmp(argv[1],"tip_exact3x3")) {
        CHECK(!sample(512),"first tip absent");
        for(y=25;y<=27;y++) for(x=9;x<=11;x++) CHECK(fb[y][x]==UI_STEPS,"centered square tip absent");
        CHECK(sensorTipValid,"tip ownership flag absent");
    } else if(!strcmp(argv[1],"extreme_transitions")) {
        for(i=0;i<216;i++) CHECK(!sample(i%2?1023:0),"steep transition erased history or left orange trail");
    } else if(!strcmp(argv[1],"separator_outside_tip")) {
        const u16 values[]={0,1023,484,498,512,526,540};
        for(i=0;i<756;i++) {CHECK(!sample(values[i%7]),"separator or waveform differs");}
    } else if(!strcmp(argv[1],"restore_exact_underlay")) {
        for(i=0;i<300;i++) CHECK(!sample((u16)((i*67)%1024)),"moving tip lost blue underlay");
        Sensor_RestoreTip();
        for(y=0;y<160;y++) for(x=0;x<128;x++) CHECK(fb[y][x]==blue[y][x],"RestoreTip did not restore exact blue/border/bg underlay");
        CHECK(!sensorTipValid,"restored tip remains owned");
        {unsigned before=writes;Sensor_RestoreTip();CHECK(writes==before,"second tip restore generated writes");}
    } else if(!strcmp(argv[1],"wrap_no_connection")) {
        for(i=0;i<108;i++) CHECK(!sample(i%2?1023:0),"first sweep differs");
        CHECK(!sample(512),"wrap joined right edge to left edge");CHECK(!sample(0),"postwrap line differs");
    } else if(!strcmp(argv[1],"reentry_reset")) {
        for(i=0;i<37;i++) CHECK(!sample((u16)(i*27)),"preentry differs");
        ref_begin();CHECK(!sensorTipValid && !sensorHasPoint && sensorX==10,"entry retained old tip or sweep");
        for(i=0;i<sizeof(sensorHistory);i++) CHECK(((u8*)sensorHistory)[i]==0,"entry did not clear history");
        CHECK(!sample(1023),"reentry drew stale trail");
    } else if(!strcmp(argv[1],"history_clip_and_colors")) {
        Sensor_HistoryPoint(-1,-1);Sensor_HistoryPoint(128,160);Sensor_HistoryPoint(9,8);Sensor_HistoryPoint(118,8);
        CHECK(!out_of_bounds,"history point clipping failed");
        CHECK(Sensor_HistoryColor(9,8)==UI_BACKGROUND && Sensor_HistoryColor(118,8)==UI_BACKGROUND,"outside history color differs");
        Sensor_HistoryPoint(10,8);CHECK(Sensor_HistoryColor(10,8)==UI_GROUP,"blue history missing");
        Sensor_HistoryPoint(10,3);Sensor_HistoryPoint(10,45);
        CHECK(Sensor_HistoryColor(10,3)==UI_GROUP && Sensor_HistoryColor(10,45)==UI_GROUP,"history boundary pixels missing");
        {unsigned before=writes;
         Sensor_HistoryPoint(10,2);Sensor_HistoryPoint(10,46);Sensor_HistoryPoint(10,80);Sensor_HistoryPoint(10,137);
         CHECK(writes==before,"clipped history point wrote protected rows");}
        CHECK(Sensor_HistoryColor(10,46)==UI_BACKGROUND && fb[46][10]==UI_BORDER,"separator must stay outside wave history");
    } else if(!strcmp(argv[1],"many_sweeps_100")) {
        for(i=0;i<108*101;i++) CHECK(!sample((u16)((i*997)%65536)),"long sweep differs");
    } else if(!strcmp(argv[1],"preview")) {
        static const u16 pulse[]={498,498,510,550,630,730,850,930,850,700,580,500,450,420,440,470,490,498};
        FILE *output; CHECK(argc==3,"preview output absent");
        for(i=0;i<106;i++) CHECK(!sample(pulse[i%18]),"preview reference differs");
        CHECK(!sample(498),"preview final marker differs");
        output=fopen(argv[2],"wb");CHECK(output!=NULL,"cannot open preview");
        fputs("P6\n128 84\n255\n",output);
        for(y=0;y<84;y++) for(x=0;x<128;x++) {
            unsigned char rgb[3]={18,18,18};
            if(fb[y][x]==UI_GROUP) {rgb[0]=45;rgb[1]=234;rgb[2]=222;}
            else if(fb[y][x]==UI_STEPS) {rgb[0]=245;rgb[1]=167;rgb[2]=66;}
            else if(fb[y][x]==UI_BORDER) rgb[0]=rgb[1]=rgb[2]=48;
            fwrite(rgb,1,3,output);
        }
        CHECK(fclose(output)==0,"preview write failed");
    } else CHECK(0,"unknown wave case");
    CHECK(!out_of_bounds,"wave went out of bounds");return 0;
}
'''

def build_groups(project, source):
    fn = lambda name, symbol: base.function(source[name], symbol, 'user/api/' + name)
    macros = '\n'.join(re.findall(r'(?m)^#define\s+HEART_\w+[^\n]*', source['led.h']+'\n'+source['led.c']))
    state = '\n'.join(re.findall(r'(?m)^static volatile (?:u8|u16) heartSound\w+\s*=[^;]*;', source['led.c']))
    sound = COMMON + SOUND_STUB + '\n'+macros+'\n'+state
    for name in ['HeartSound_SetPage','HeartSound_Toggle','HeartSound_IsMuted','HeartSound_OnBeat','HeartSound_Tick2ms']:
        sound += fn('led.c',name)
    timer=source['timer.c']
    sound += timer[timer.index('volatile int BPM'):timer.index('void TIM3_Int_Init')]
    sound += fn('timer.c','TIM3_IRQHandler') + SOUND_TEST
    rtc=source['rtc.c'];match=re.search(r'enum\s*\{\s*DIAL_HAND_SIZE\b',rtc)
    if not match:raise ValueError('RTC hand block missing')
    display=COMMON+base.LCD_STUB+base.DISPLAY_STUB
    display+=fn('lcd.c','LCD_ShowString').replace('LCD_ShowString','Raster_ShowString')+base.DISPLAY_LAYOUT
    display+=fn('lcd.c','LcdDraw_Circle')+rtc[match.start():]+base.DISPLAY_TEST
    wave_state='\n'.join(re.findall(r'(?m)^static (?:u8|u16|int|u32) sensor\w+[^\n;]*;',source['xinlv.c']))
    wave=COMMON+WAVE_STUB+wave_state
    for name in ['Sensor_HistoryColor','Sensor_RestoreTip','Sensor_HistoryPoint','Sensor_HistoryLine','Sensor_DrawTip','Sensor_Enter','Show_Sensor']:
        wave+=fn('xinlv.c',name)
    wave+=WAVE_TEST
    return [
        ('sound',sound,['default_offpage','intro_exact600ms','intro_suppresses_beats','intro_actual_isr','active_entry_no_restart','mute_cancels_intro','exit_cancels_intro','unmute_restarts_intro','rapid_toggles','muted_page_entry','regular80ms_after_intro','mute_exit_normalbeat','isr_qualified_beat','isr_firstbeat_and_spurious','interrupt_mask']),
        ('display',display,['packed_masks','hand_geometry','text_layout','same_second','overlap','minute_rollover','hour12_rollover','date_rollover','static_frame','reentry','screen_bounds']),
        ('wave',wave,['first_sample_and_clamp','tip_exact3x3','extreme_transitions','separator_outside_tip','restore_exact_underlay','wrap_no_connection','reentry_reset','history_clip_and_colors','many_sweeps_100'])]


def png_from_ppm(ppm_path, png_path):
    data=ppm_path.read_bytes()
    signature,dimensions,maximum,pixels=data.split(b'\n',3)
    width,height=map(int,dimensions.split())
    if signature!=b'P6' or maximum!=b'255' or len(pixels)!=width*height*3:
        raise ValueError('invalid framebuffer preview')
    def chunk(kind,payload):
        return struct.pack('>I',len(payload))+kind+payload+struct.pack('>I',zlib.crc32(kind+payload)&0xffffffff)
    rows=b''.join(b'\0'+pixels[y*width*3:(y+1)*width*3] for y in range(height))
    image=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,height,8,2,0,0,0))
    image+=chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')
    png_path.write_bytes(image)


def run(project,gcc,preview=False):
    paths=['user/api/'+name for name in ('led.c','led.h','rtc.c','lcd.c','xinlv.c','timer.c')]
    paths+=['checks/test3_regression.py']
    raw={name:(project/name).read_bytes() for name in paths}
    source={Path(name).name:data.decode('gbk').replace('\r\n','\n').replace('\r','') for name,data in raw.items() if name.endswith(('.c','.h'))}
    groups=build_groups(project,source)
    results=[];commands=[]
    with tempfile.TemporaryDirectory(prefix='test4_regression_') as directory:
        build=Path(directory)
        for group,code,cases in groups:
            cfile,exe=build/(group+'.c'),build/(group+'.exe');cfile.write_text(code,encoding='utf-8')
            command=[str(gcc),'-std=c99','-O2','-Wall','-Wextra','-Werror=implicit-function-declaration',str(cfile),'-o',str(exe),'-lm']
            commands.append(command)
            compiled=subprocess.run(command,capture_output=True,text=True,errors='replace',timeout=30)
            if compiled.returncode:
                detail=compiled.stdout+compiled.stderr
                results.extend({'name':group+'.'+case,'passed':False,'detail':detail} for case in cases)
                print('FAIL '+group+'.compile\n'+detail);continue
            print('COMPILE '+group+': actual firmware C, MinGW GCC C99/O2')
            for case in cases:
                try:
                    executed=subprocess.run([str(exe),case],capture_output=True,text=True,errors='replace',timeout=30)
                    ok=executed.returncode==0;detail=executed.stdout+executed.stderr
                except subprocess.TimeoutExpired:
                    ok=False;detail='timeout after30seconds'
                results.append({'name':group+'.'+case,'passed':ok,'detail':detail.strip()})
                print(('PASS ' if ok else 'FAIL ')+group+'.'+case+(': '+detail.strip() if detail.strip() else ''))
        if preview:
            ppm=build/'wave_preview.ppm'
            rendered=subprocess.run([str(build/'wave.exe'),'preview',str(ppm)],capture_output=True,text=True,errors='replace',timeout=30)
            if rendered.returncode:
                raise ValueError('framebuffer preview failed: '+rendered.stdout+rendered.stderr)
            png_from_ppm(ppm,HERE/'test4_wave_preview.png')
    unchanged=all((project/name).read_bytes()==data for name,data in raw.items())
    results.append({'name':'source.and_inherited_checks_unchanged','passed':unchanged,'detail':''})
    passed=sum(item['passed'] for item in results);failed=len(results)-passed
    evidence={'project':str(project),'gcc':str(gcc),'encoding':'GBK','source_sha256':{name:hashlib.sha256(data).hexdigest() for name,data in raw.items()},'compile_commands':commands,'results':results,'passed':passed,'failed':failed}
    path=HERE/'test4_results.json';path.write_text(json.dumps(evidence,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'RESULT {project.name}: {passed} passed, {failed} failed');print('Evidence:',path)
    return bool(failed)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project',type=Path,default=HERE.parent,help='firmware root; relative paths use cwd, default: script parent project')
    parser.add_argument('--gcc',type=Path,default=GCC,help='GCC executable path; default: gcc on PATH; relative paths use cwd')
    parser.add_argument('--preview',action='store_true',help='save actual C waveform framebuffer crop as test4_wave_preview.png')
    args=parser.parse_args()
    if args.gcc is None:
        parser.error('gcc not found on PATH; pass --gcc /path/to/gcc')
    try:sys.exit(run(args.project.resolve(),args.gcc.resolve(),args.preview))
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        print('ERROR:',exc,file=sys.stderr);sys.exit(2)

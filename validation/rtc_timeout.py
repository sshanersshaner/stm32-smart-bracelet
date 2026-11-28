"""RTC host smoke check; defaults to this script's project, from any cwd."""
from pathlib import Path
import argparse
import re, shutil, subprocess
root=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--project',type=Path,default=root,help='firmware root; relative paths use cwd, default: script parent project')
parser.add_argument('--gcc',type=Path,default=shutil.which('gcc'),help='GCC executable path; default: gcc on PATH; relative paths use cwd')
args=parser.parse_args()
if args.gcc is None:
    parser.error('gcc not found on PATH; pass --gcc /path/to/gcc')
source=(args.project.resolve()/'user/api/rtc.c').read_bytes().decode('gbk')
# Compile the actual RTC control functions with a clock/register model.
start=source.index('static uint8_t rtcReady')
end=source.index('//中断服务函数')
config=source[start:end]
adjust=re.search(r'void RTC_Adjust\(void\)\s*\{.*?\n\}',source,re.S).group(0)
common=r'''
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <time.h>
typedef uint32_t u32;
#define ENABLE 1
#define RESET 0
#define SET 1
#define RCC_APB1Periph_BKP 1
#define RCC_APB1Periph_PWR 2
#define BKP_DR1 1
#define RCC_BDCR_RTCEN 0x8000
#define RCC_BDCR_RTCSEL 0x300
#define RCC_RTCCLKSource_LSE 0x100
#define RCC_RTCCLKSource_LSI 0x200
#define RCC_LSE_ON 1
#define RCC_LSE_OFF 0
#define RCC_FLAG_LSERDY 1
#define RCC_FLAG_LSIRDY 2
#define RTC_CRL_RSF 8
#define RTC_CRL_RTOFF 32
#define RTC_IT_SEC 1
#define RTC_IRQn 3
struct {uint32_t CRL;} rtc;
struct {uint32_t BDCR;} rcc;
#define RTC (&rtc)
#define RCC (&rcc)
typedef struct {int NVIC_IRQChannel,NVIC_IRQChannelCmd,NVIC_IRQChannelPreemptionPriority,NVIC_IRQChannelSubPriority;} NVIC_InitTypeDef;
static u32 ticks, pre, counter;
static int lse, lsi, lsi_enabled, sync_ok, writes_ok=1, resets, irqs, backup;
static u32 tick(void) { ++ticks; if(sync_ok) rtc.CRL |= RTC_CRL_RSF; return ticks; }
#define runtime tick()
void RCC_APB1PeriphClockCmd(int a,int b) {(void)a;(void)b;}
void PWR_BackupAccessCmd(int a) {(void)a;}
int BKP_ReadBackupRegister(int a) {(void)a;return backup;}
void BKP_WriteBackupRegister(int a,int b) {(void)a;backup=b;}
void BKP_DeInit(void) {rcc.BDCR=0;backup=0;resets++;}
void RCC_LSEConfig(int a) {(void)a;}
void RCC_LSICmd(int a) {lsi_enabled=a;}
int RCC_GetFlagStatus(int f) {return f==RCC_FLAG_LSERDY?lse:(lsi && lsi_enabled);}
void RCC_RTCCLKConfig(int a) {rcc.BDCR=(rcc.BDCR&~RCC_BDCR_RTCSEL)|a;}
void RCC_RTCCLKCmd(int a) {(void)a;rcc.BDCR|=RCC_BDCR_RTCEN;}
void RTC_SetPrescaler(u32 v) {pre=v; if(!writes_ok) rtc.CRL &= ~RTC_CRL_RTOFF;}
void RTC_SetCounter(u32 v) {counter=v; if(!writes_ok) rtc.CRL &= ~RTC_CRL_RTOFF;}
void RTC_ITConfig(int a,int b) {(void)a;(void)b;}
void NVIC_Init(NVIC_InitTypeDef *v) {(void)v;irqs++;}
void RTC_Adjust(void);
'''
tests=r'''
static void reset(void) {ticks=0;pre=0;counter=0;lse=1;lsi=1;lsi_enabled=0;sync_ok=1;writes_ok=1;resets=0;irqs=0;backup=0;rtc.CRL=RTC_CRL_RTOFF;rcc.BDCR=0;}
int main(void) {
reset(); Rtc_Config(); assert(rtcReady && pre==32767 && backup==0xA5A5 && irqs==1); puts("LSE normal init: PASS");
u32 old=counter; resets=0; Rtc_Config(); assert(rtcReady && resets==0 && counter==old); puts("backup preserved: PASS");
reset(); lse=0; Rtc_Config(); assert(rtcReady && pre==39999 && (rcc.BDCR&RCC_BDCR_RTCSEL)==RCC_RTCCLKSource_LSI && ticks<2300); puts("LSE absent fallback bounded: PASS");
lsi_enabled=0;resets=0;old=counter; Rtc_Config(); assert(rtcReady && lsi_enabled && resets==0 && counter==old); puts("retained LSI reset restore: PASS");
reset(); lse=0;lsi=0; Rtc_Config(); assert(!rtcReady && ticks<2300); puts("both oscillators absent bounded: PASS");
reset();sync_ok=0; Rtc_Config(); assert(!rtcReady && ticks<200); puts("RTC sync failure bounded: PASS");
reset();rtc.CRL=0; Rtc_Config(); assert(!rtcReady && ticks<200); puts("RTC write-ready failure bounded: PASS");
reset();writes_ok=0; Rtc_Config(); assert(!rtcReady && backup==0 && ticks<300); puts("RTC write completion failure bounded: PASS");
reset();rtcReady=0;RTC_Adjust();assert(counter==0);puts("adjust unavailable RTC returns: PASS");
return 0;
}
'''
out=Path(__file__).resolve().parent
c=out/'rtc_model.c'
c.write_text(common+config+adjust+tests,encoding='utf-8')
exe=out/'rtc_model.exe'
subprocess.run([str(args.gcc.resolve()),'-std=c99',str(c),'-o',str(exe)],check=True)
subprocess.run([str(exe)],check=True,timeout=5)

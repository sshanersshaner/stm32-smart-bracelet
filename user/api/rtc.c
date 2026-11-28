#include "rtc.h"
#include "delay.h"
#include "string.h"
#include "stdlib.h"

static uint8_t rtcReady = 0;

static uint8_t Rtc_WaitFlag(uint16_t flag)
{
    u32 start = runtime;
    while((RTC->CRL & flag) == 0)
        if((u32)(runtime - start) >= 100) return 0;
    return 1;
}

struct tm nowtime2 = {0,06,9,18,11-1,2026-1900};
struct tm nowtime1 = {0};
void Rtc_Config(void)
{
    u32 start;
    u32 prescaler = 32767;
    uint8_t fresh;
    NVIC_InitTypeDef nuic = {0};
    RCC_APB1PeriphClockCmd(RCC_APB1Periph_BKP | RCC_APB1Periph_PWR, ENABLE);
    PWR_BackupAccessCmd(ENABLE);
    fresh = BKP_ReadBackupRegister(BKP_DR1) != 0xA5A5 ||
            (RCC->BDCR & RCC_BDCR_RTCEN) == 0 ||
            (RCC->BDCR & RCC_BDCR_RTCSEL) == 0;
    rtcReady = 0;
    if(fresh)
    {
        BKP_DeInit();
        RCC_LSEConfig(RCC_LSE_ON);
        start = runtime;
        while(RCC_GetFlagStatus(RCC_FLAG_LSERDY) == RESET)
        {
            if((u32)(runtime - start) >= 2000) break;
        }
        if(RCC_GetFlagStatus(RCC_FLAG_LSERDY) == SET)
            RCC_RTCCLKConfig(RCC_RTCCLKSource_LSE);
        else
        {
            RCC_LSEConfig(RCC_LSE_OFF);
            RCC_LSICmd(ENABLE);
            start = runtime;
            while(RCC_GetFlagStatus(RCC_FLAG_LSIRDY) == RESET)
            {
                if((u32)(runtime - start) >= 100)
                {
                    printf("RTC clock unavailable\r\n");
                    return;
                }
            }
            RCC_RTCCLKConfig(RCC_RTCCLKSource_LSI);
            prescaler = 39999; // Nominal 40 kHz; less accurate than LSE.
            printf("RTC: LSE timeout, using approximate LSI clock\r\n");
        }
    }
    if((RCC->BDCR & RCC_BDCR_RTCSEL) == RCC_RTCCLKSource_LSI)
    {
        RCC_LSICmd(ENABLE); // LSI is disabled by a system reset.
        start = runtime;
        while(RCC_GetFlagStatus(RCC_FLAG_LSIRDY) == RESET)
            if((u32)(runtime - start) >= 100) return;
    }
    RCC_RTCCLKCmd(ENABLE);
    RTC->CRL &= (uint16_t)~RTC_CRL_RSF;
    if(!Rtc_WaitFlag(RTC_CRL_RSF) || !Rtc_WaitFlag(RTC_CRL_RTOFF)) return;
    rtcReady = 1;
    if(fresh)
    {
        RTC_SetPrescaler(prescaler);
        if(!Rtc_WaitFlag(RTC_CRL_RTOFF)) { rtcReady = 0; return; }
        RTC_Adjust();
        if(!rtcReady) return;
        BKP_WriteBackupRegister(BKP_DR1, 0xA5A5);
    }
    RTC_ITConfig(RTC_IT_SEC, ENABLE);
    if(!Rtc_WaitFlag(RTC_CRL_RTOFF)) { rtcReady = 0; return; }
    nuic.NVIC_IRQChannel = RTC_IRQn;
    nuic.NVIC_IRQChannelCmd = ENABLE;
    nuic.NVIC_IRQChannelPreemptionPriority = 1;
    nuic.NVIC_IRQChannelSubPriority = 0;
    NVIC_Init(&nuic);
}


//中断服务函数
volatile uint8_t rtcflag = 0;
void RTC_IRQHandler(void)
{
	if(RTC_GetITStatus(RTC_IT_SEC) == SET)
	{
		RTC_ClearITPendingBit(RTC_IT_SEC);//清除中断标志位
		rtcflag = 1;
	}
}

//时间校准
void RTC_Adjust(void)
{
    time_t seconds;
    if(!rtcReady || !Rtc_WaitFlag(RTC_CRL_RTOFF)) return;
    seconds = mktime(&nowtime2);
    RTC_SetCounter(seconds);
    if(!Rtc_WaitFlag(RTC_CRL_RTOFF)) rtcReady = 0;
}

//时间显示

void Rtc_Display(void)
{
	if(rtcflag == 1)
	{
		rtcflag = 0;
		time_t s1 = RTC_GetCounter();
		nowtime1 = *localtime(&s1);
//		printf("%d年%d月%d日\r\n",nowtime1.tm_year+1900,nowtime1.tm_mon+1,nowtime1.tm_mday);
//		printf("%d-%d-%d\r\n",nowtime1.tm_hour,nowtime1.tm_min,nowtime1.tm_sec);
	}
}

/* Hand pixels occupy a 65x65 area clear of the labels and circle.
 * Two 2-bit layers cost 2114 bytes; no full-screen framebuffer is needed. */
enum { DIAL_HAND_SIZE = 65, DIAL_HAND_BYTES = (65 * 65 + 3) / 4 };
static u8 dialPrevious[DIAL_HAND_BYTES];
static u8 dialNext[DIAL_HAND_BYTES];
static u8 timeValid = 0;
static u8 dialValid = 0;
static u32 dialSecond = 0;
u32 sec_time = 0;
char buf[32] = {0};
struct tm now_time;

void Display_Reset(void)
{
    timeValid = 0;
    dialValid = 0;
    memset(dialPrevious,0,sizeof(dialPrevious));
}

void Display_Time(void)
{
    time_t seconds = RTC_GetCounter();
    struct tm *converted;
    if(timeValid && sec_time == (u32)seconds) return;
    converted = localtime(&seconds);
    if(converted == NULL) return;
    sec_time = (u32)seconds;
    now_time = *converted;
    sprintf(buf,"%04d/%02d/%02d",now_time.tm_year + 1900,
            now_time.tm_mon + 1,now_time.tm_mday);
    LCD_ShowString(34,8,(const u8*)buf,UI_TEXT,UI_BACKGROUND,12,0);
    sprintf(buf,"%02d:%02d:%02d",now_time.tm_hour,now_time.tm_min,now_time.tm_sec);
    LCD_ShowString(32,26,(const u8*)buf,UI_TEXT,UI_BACKGROUND,16,0);
    timeValid = 1;
}

static u8 Dial_GetPixel(const u8 *layer,u16 pixel)
{
    return (layer[pixel / 4] >> ((pixel % 4) * 2)) & 3;
}

static void Dial_SetPixel(u8 *layer,int x,int y,u8 color)
{
    u16 pixel;
    u8 shift;
    if(x < 0 || x >= DIAL_HAND_SIZE || y < 0 || y >= DIAL_HAND_SIZE) return;
    pixel = y * DIAL_HAND_SIZE + x;
    shift = (pixel % 4) * 2;
    layer[pixel / 4] = (layer[pixel / 4] & ~(3 << shift)) | (color << shift);
}

static void Dial_Hand(double angle,int length,u8 color)
{
    int x = 32, y = 32;
    int endX = 32 + (int)(length * sin(angle));
    int endY = 32 - (int)(length * cos(angle));
    int dx = abs(endX - x), dy = -abs(endY - y);
    int sx = x < endX ? 1 : -1, sy = y < endY ? 1 : -1;
    int error = dx + dy, twice;
    for(;;)
    {
        Dial_SetPixel(dialNext,x,y,color);
        if(x == endX && y == endY) break;
        twice = 2 * error;
        if(twice >= dy) { error += dy; x += sx; }
        if(twice <= dx) { error += dx; y += sy; }
    }
}

void Display_Dial(void)
{
    static const u16 colors[4] = {UI_BACKGROUND,UI_TEXT,UI_SCHOOL,UI_GROUP};
    u16 pixel;
    u8 color;
    int i, x, y;
    char label[3];
    double angle;
    if(!timeValid || (dialValid && dialSecond == sec_time)) return;
    if(!dialValid)
    {
        LcdDraw_Circle(x0_time,y0_time,50,UI_BORDER);
        for(i = 1; i <= 12; i++)
        {
            angle = 30.0 * i * pi / 180.0;
            x = x0_time + (int)(40 * sin(angle)) - (i < 10 ? 3 : 6);
            y = y0_time - (int)(40 * cos(angle)) - 6;
            sprintf(label,"%d",i);
            LCD_ShowString(x,y,(const u8*)label,UI_TEXT,UI_BACKGROUND,12,0);
        }
    }
    memset(dialNext,0,sizeof(dialNext));
    angle = ((now_time.tm_hour % 12) * 30.0 + now_time.tm_min * 0.5) * pi / 180.0;
    Dial_Hand(angle,18,3);
    Dial_Hand((now_time.tm_min * 6.0) * pi / 180.0,25,2);
    Dial_Hand((now_time.tm_sec * 6.0) * pi / 180.0,30,1);
    for(pixel = 0; pixel < DIAL_HAND_SIZE * DIAL_HAND_SIZE; pixel++)
    {
        color = Dial_GetPixel(dialNext,pixel);
        if(color != Dial_GetPixel(dialPrevious,pixel))
            LCD_DrawPoint(x0_time - 32 + pixel % DIAL_HAND_SIZE,
                          y0_time - 32 + pixel / DIAL_HAND_SIZE,colors[color]);
    }
    memcpy(dialPrevious,dialNext,sizeof(dialPrevious));
    dialSecond = sec_time;
    dialValid = 1;
}

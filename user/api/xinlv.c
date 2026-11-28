#include "xinlv.h"
#include "delay.h"
#include "sound_icons.h"
#include "string.h"


void Sensor_Init(void)
{
	Adc_Init();
	TIM3_Int_Init(1999,71);//定时周期2ms
//	/* TIM3 重新开时钟，开始计时 */
	RCC_APB1PeriphClockCmd(RCC_APB1Periph_TIM3,ENABLE);
}
/* Page-local drawing state; sound timing stays in TIM3. */
static u16 sensorX = 10;
static u16 sensorY = 0;
static u8 sensorHasPoint = 0;
static u8 sensorTextValid = 0;
static int sensorBpm = -1, sensorIbi = -1;
static u32 sensorDrawTime = 0;
/* 1 bit per historical trace pixel: 108 columns x 43 rows = 648 bytes.
 * This underlay restores the moving orange tip without erasing old blue lines. */
static u8 sensorHistory[108][6];
static u8 sensorTipValid = 0;
static u16 sensorTipX, sensorTipY;

void Sensor_DrawSoundIcon(void)
{
    const u8 *icon = HeartSound_IsMuted() ? volume_mute : volume_on;
    u16 pixel;
    LCD_Address_Set(106,140,121,155);
    for(pixel = 0; pixel < 256; pixel++)
        LCD_WR_DATA((icon[pixel / 8] & (0x80 >> (pixel % 8))) ? UI_TEXT : UI_BACKGROUND);
}

void Sensor_Enter(void)
{
    sensorX = 10;
    sensorHasPoint = 0;
    sensorTipValid = 0;
    memset(sensorHistory,0,sizeof(sensorHistory));
    sensorTextValid = 0;
    sensorDrawTime = runtime - 20;
    Sensor_DrawSoundIcon();
}

void Sensor(void)
{
    char buff[16];
    u8 selected = 0;
    int bpm = BPM, ibi = IBI;
    u32 now = runtime;
    if((u32)(now - sensorDrawTime) >= 20)
    {
        sensorDrawTime = now;
        Show_Sensor((u16)Signal);
    }
    if(sensorTextValid && bpm == sensorBpm && ibi == sensorIbi) return;
    sensorTextValid = 1;
    sensorBpm = bpm;
    sensorIbi = ibi;
    LCD_ShowChinese(10,120,(u8*)"心率",UI_TEXT,UI_BACKGROUND,16,0);
    LCD_ShowChinese(10,140,(u8*)"节拍",UI_TEXT,UI_BACKGROUND,16,0);
    sprintf(buff,":%3d",bpm);
    LCD_ShowString(44,120,(const u8*)buff,UI_TEXT,UI_BACKGROUND,16,0);
    sprintf(buff,":%4d",ibi);
    LCD_ShowString(44,140,(const u8*)buff,UI_TEXT,UI_BACKGROUND,16,0);
    if(bpm > 130) selected = 1;
    else if(bpm > 56) selected = 2;
    else if(bpm > 30) selected = 3;
    else if(bpm >= 0) selected = 4;
    LCD_ShowChinese(10,52,(u8*)"有点激动",selected == 1 ? RED : UI_TEXT,UI_BACKGROUND,16,0);
    LCD_ShowChinese(10,68,(u8*)"你个健人",selected == 2 ? RED : UI_TEXT,UI_BACKGROUND,16,0);
    LCD_ShowChinese(10,84,(u8*)"有点心动",selected == 3 ? RED : UI_TEXT,UI_BACKGROUND,16,0);
    LCD_ShowChinese(10,100,(u8*)"有点思乐",selected == 4 ? RED : UI_TEXT,UI_BACKGROUND,16,0);
}

static u16 Sensor_HistoryColor(int x,int y)
{
    int row;
    if(x < 10 || x > 117 || y < 3 || y > 45) return UI_BACKGROUND;
    row = y - 3;
    return sensorHistory[x - 10][row / 8] & (1 << (row % 8)) ? UI_GROUP : UI_BACKGROUND;
}

static void Sensor_RestoreTip(void)
{
    int x,y;
    if(!sensorTipValid) return;
    for(y = sensorTipY - 1; y <= sensorTipY + 1; y++)
        for(x = sensorTipX - 1; x <= sensorTipX + 1; x++)
            LCD_DrawPoint(x,y,Sensor_HistoryColor(x,y));
    sensorTipValid = 0;
}

static void Sensor_HistoryPoint(int x,int y)
{
    int row = y - 3;
    if(x < 10 || x > 117 || y < 3 || y > 45) return;
    sensorHistory[x - 10][row / 8] |= 1 << (row % 8);
    LCD_DrawPoint(x,y,UI_GROUP);
}

static void Sensor_HistoryLine(int x0,int y0,int x1,int y1)
{
    int dx = x1 > x0 ? x1 - x0 : x0 - x1;
    int dy = y1 > y0 ? y0 - y1 : y1 - y0;
    int sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
    int error = dx + dy, twice;
    for(;;)
    {
        Sensor_HistoryPoint(x0,y0);
        if(x0 == x1 && y0 == y1) break;
        twice = error * 2;
        if(twice >= dy) { error += dy; x0 += sx; }
        if(twice <= dx) { error += dx; y0 += sy; }
    }
}

static void Sensor_DrawTip(u16 x,u16 y)
{
    int dx,dy;
    for(dy = -1; dy <= 1; dy++)
        for(dx = -1; dx <= 1; dx++)
            LCD_DrawPoint(x + dx,y + dy,UI_STEPS);
    sensorTipX = x;
    sensorTipY = y;
    sensorTipValid = 1;
}

void Show_Sensor(u16 signal)
{
    u16 y,row;
    Sensor_RestoreTip();
    if(signal > 1023) signal = 1023;
    y = 44 - (u32)signal * 36 / 1023;
    /* Clear only the current sweep column, including both end pixels. */
    memset(sensorHistory[sensorX - 10],0,sizeof(sensorHistory[0]));
    LCD_Address_Set(sensorX,3,sensorX,45);
    for(row = 3; row <= 45; row++) LCD_WR_DATA(UI_BACKGROUND);
    if(sensorHasPoint)
        Sensor_HistoryLine(sensorX - 1,sensorY,sensorX,y);
    else
        Sensor_HistoryPoint(sensorX,y);
    Sensor_DrawTip(sensorX,y);
    sensorY = y;
    sensorHasPoint = 1;
    if(++sensorX > 117)
    {
        sensorX = 10;
        sensorHasPoint = 0;
    }
}

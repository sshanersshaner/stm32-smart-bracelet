#ifndef _XINLV_H_
#define _XINLV_H_

#include "stm32f10x.h"
#include "stdio.h"
#include "timer.h"
#include "adc.h"
#include "lcd.h"

extern volatile int IBI;          //相邻节拍时间
extern volatile int BPM;          //心率值             
extern volatile int Signal;       //原始信号值            
extern volatile unsigned char QS; //发现心跳标志

void Sensor_Init(void);
void sendDataToProcessing(u8 symbol, int16_t dat );
void Sensor_Enter(void);
void Sensor_DrawSoundIcon(void);
void Sensor(void);
void Show_Sensor(u16 signal);
#endif


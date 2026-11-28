#ifndef _RTC_H_
#define _RTC_H_

#include "stm32f10x.h"
#include "stdio.h"
#include "time.h"
#include "math.h"
#include "lcd.h"

#define x0_time 64
#define y0_time 104
#define r_time  20
#define pi 3.14159265358979323846
extern struct tm nowtime2;
void Rtc_Config(void);
void RTC_Adjust(void);
void Rtc_Display(void);
void Display_Reset(void);
void Display_Time(void);
void Display_Dial(void);
#endif


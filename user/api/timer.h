#ifndef _TIMER_H
#define _TIMER_H

#include "stm32f10x.h"
#include "led.h"
#define true  1
#define false 0
extern volatile int BPM;//ÐÄÂÊ
void TIM3_Int_Init(u16 arr,u16 psc);

#endif


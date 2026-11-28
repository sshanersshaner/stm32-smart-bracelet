#ifndef _DELAY_H_
#define _DELAY_H_

#include "stm32f10x.h"



void Delay_Config(void);
extern volatile u32 runtime;
void Delay_usnop(u32 time);
void Delay_msnop(u32 time);
void Delay_nus(u32 time);
void Delay_nms(u32 time);
void Delay_ms(u32 time);
extern volatile u32 ledtime;
extern volatile u32 keytime;
extern volatile u32 viewtime;
extern volatile u32 viewtime1;
extern volatile u32 sendtime;
#define Delay_mus_nop Delay_msnop
#endif

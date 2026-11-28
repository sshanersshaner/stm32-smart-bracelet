#ifndef _MAIN_H_
#define _MAIN_H_

#include "stm32f10x.h"
#include "stdio.h"
#include "string.h"
#include "delay.h"
#include "uart.h"
#include "led.h"
#include "key.h"
#include "lcd.h"
#include "rtc.h"
#include "xinlv.h"
#include "picture.h"
#include "mpu6050.h"
#include "StepCount.h"
#include "dht11.h"
#include "blu.h"
//关闭JTAG功能，打开SWD功能
inline void JTAG_SWD_Config(void)
{
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_AFIO,ENABLE);
	
	GPIO_PinRemapConfig(GPIO_Remap_SWJ_JTAGDisable,ENABLE);
}

#endif


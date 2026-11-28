#ifndef _DHT_H_
#define _DHT_H_

#include "stm32f10x.h"
#include "stdio.h"
#include "lcd.h"
#include "string.h"
#include "delay.h"
#define DHT_OUT 0
#define DHT_IN 1
#define DHT_L (GPIO_ResetBits(GPIOC,GPIO_Pin_9))
#define DHT_H (GPIO_SetBits(GPIOC,GPIO_Pin_9))
#define DHT_DATA (GPIO_ReadInputDataBit(GPIOC,GPIO_Pin_9))

extern int hum;
extern int tem;
void DHT_Config(u8 mode);
u8 GET_DHTDATA(void);
#endif


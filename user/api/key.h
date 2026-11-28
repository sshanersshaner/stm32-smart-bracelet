#ifndef _KEY_H_
#define _KEY_H_

#include "stm32f10x.h"
#define KEY1 GPIO_ReadInputDataBit(GPIOA,GPIO_Pin_0)
#define KEY2 GPIO_ReadInputDataBit(GPIOB,GPIO_Pin_8)
void Key_Init(void);
uint8_t Key_Scan(void);
uint8_t Key_GetValue(void);
#endif
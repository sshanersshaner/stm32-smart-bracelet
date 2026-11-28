#ifndef _LED_H_
#define _LED_H_

#include "stm32f10x.h"
#define LED1(x) (x)?(GPIO_ResetBits(GPIOC,GPIO_Pin_0)):(GPIO_SetBits(GPIOC,GPIO_Pin_0))
#define LED2(x) (x)?(GPIO_ResetBits(GPIOC,GPIO_Pin_1)):(GPIO_SetBits(GPIOC,GPIO_Pin_1))
#define LED3(x) (x)?(GPIO_ResetBits(GPIOC,GPIO_Pin_2)):(GPIO_SetBits(GPIOC,GPIO_Pin_2))
#define LED1_TOGGLE GPIOC->ODR ^= 0x1<<0  //1^1 = 0 0^1 = 1
#define LED2_TOGGLE GPIOC->ODR ^= 0x1<<1
#define LED3_TOGGLE GPIOC->ODR ^= 0x1<<2

#define BEEP(x) (x)?(GPIO_SetBits(GPIOA,GPIO_Pin_6)):(GPIO_ResetBits(GPIOA,GPIO_Pin_6))
#define BEEP_TOGGLE GPIOA->ODR ^= 0x1<<6  //1^1 = 0 0^1 = 1

/* PA6 -> S8050 low-side switch: high enables the active buzzer.
 * Tune duration here after listening on the board (even milliseconds, <=510). */
#define HEART_BEEP_MS 80
void HeartSound_SetPage(u8 active);
void HeartSound_Toggle(void);
u8 HeartSound_IsMuted(void);
void HeartSound_OnBeat(void);
void HeartSound_Tick2ms(void);
void Led_Init(void);
#endif


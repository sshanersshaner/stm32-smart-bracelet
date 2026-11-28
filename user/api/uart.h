#ifndef _UART_H_
#define _UART_H_

#include "stm32f10x.h"
#include "stdio.h"


void Uart1_Config(void);
int fputc(int ch,FILE*fp);
void Printf_Info(void);
#endif



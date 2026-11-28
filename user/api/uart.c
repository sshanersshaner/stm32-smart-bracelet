#include "uart.h"

//pa9 tx    pa10 rx
void Uart1_Config(void)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_USART1|RCC_APB2Periph_GPIOA,ENABLE);
	
	//GPIO的配置
	GPIO_InitTypeDef led = {0};
	led.GPIO_Mode = GPIO_Mode_AF_PP;
	led.GPIO_Pin = GPIO_Pin_9;
	led.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA,&led);
	led.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	led.GPIO_Pin = GPIO_Pin_10;
	GPIO_Init(GPIOA,&led);
	//usart的配置
	USART_InitTypeDef usart1 = {0};
	usart1.USART_BaudRate = 9600;
	usart1.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
	usart1.USART_Mode = USART_Mode_Rx|USART_Mode_Tx;
	usart1.USART_Parity = USART_Parity_No;
	usart1.USART_StopBits = USART_StopBits_1;
	usart1.USART_WordLength = USART_WordLength_8b;
  USART_Init(USART1,&usart1);
	//串口使能
	USART_Cmd(USART1,ENABLE);
}

//printf需要用fputc进行重定向
int fputc(int ch,FILE*fp)
{
	while(USART_GetFlagStatus(USART1,USART_FLAG_TC) == RESET);
	USART_SendData(USART1,ch);
	return ch;
}

//按键控制打印
void Printf_Info(void)
{
	static uint8_t cout = 0;
	switch(cout)
	{
		case 0:printf("组名：第一组\r\n");break;
		case 1:printf("成员:张三、李四\r\n");break;
		case 2:printf("班级：23机电一体化1班\r\n");break;
	}
	cout++;
	cout%=3;
}




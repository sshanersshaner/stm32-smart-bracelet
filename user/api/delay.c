#include "delay.h"

//滴答定时器初始化
void Delay_Config(void)
{
	if(SysTick_Config(72000) == 1)//配置滴答定时器为1ms延时
	{
		while(1);
	}
}


volatile u32 runtime = 0;
volatile u32 ledtime = 0;
volatile u32 viewtime = 0;
volatile u32 keytime = 0;
volatile u32 viewtime1 = 0;
volatile u32 sendtime = 0;
//定时1ms发生的中断
void SysTick_Handler(void)
{
	ledtime++;
	keytime++;
	runtime++;
	viewtime++;
	viewtime1++;
	sendtime++;
}

void Delay_ms(u32 time)
{
	u32 nowtime = runtime;
	while((u32)(runtime - nowtime) < time);
}

void Delay_usnop(u32 time)
{
	while(time--)
	{
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();		
	}
}

void Delay_nus(u32 time)
{
	while(time--)
	{
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();__NOP();
		__NOP();__NOP();		
	}
}

void Delay_nms(u32 time)
{
	u32 nowtime = runtime;
	while((u32)(runtime - nowtime) < time);
}

void Delay_msnop(u32 time)
{
	while(time--)
	{
		Delay_usnop(1000);
	}
}







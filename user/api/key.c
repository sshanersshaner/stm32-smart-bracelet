#include "key.h"


//按键初始化函数  //KEY1 PA0   KEY2 PB8
void Key_Init(void)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA,ENABLE);
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB,ENABLE);
	//GPIO的配置
	GPIO_InitTypeDef led = {0};
	led.GPIO_Mode = GPIO_Mode_IN_FLOATING;//浮空输入
	led.GPIO_Pin = GPIO_Pin_0;
	led.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA,&led);
	
	led.GPIO_Pin = GPIO_Pin_8;
	GPIO_Init(GPIOB,&led);	
}

#include "delay.h"
//按键检测函数
uint8_t Key_Scan(void)
{
	if(KEY1 == 1)
	{
		Delay_ms(10);//消抖
		if(KEY1 == 1)//按键为真正按下
		{
			//松手检测
			while(KEY1 == 1);
			return 1;
		}
	}
	if(KEY2 == 0)
	{
		Delay_ms(10);//消抖
		if(KEY2 == 0)//按键为真正按下
		{
			//松手检测
			while(KEY2 == 0);
			return 2;
		}
	}
	return 0;
}

//非阻塞按键检测代码
uint8_t Key_GetValue(void)
{
    static uint8_t candidate = 0, stable = 0, count = 0;
    uint8_t raw = KEY1 == 1 ? 1 : (KEY2 == 0 ? 2 : 0);
    uint8_t released;
    if(raw != candidate)
    {
        candidate = raw;
        count = 1;
    }
    else if(count < 3) count++;
    if(count == 3 && stable != candidate)
    {
        released = stable;
        stable = candidate;
        if(stable == 0) return released;
    }
    return 0;
}

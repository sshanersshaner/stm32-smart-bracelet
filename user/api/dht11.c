#include "dht11.h"
#include "environment_icons.h"

extern uint8_t mode;
//dht11的数据引脚选为 pc9
void DHT_Config(u8 mode)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC,ENABLE);
	//gpio配置
	GPIO_InitTypeDef led = {0};
	led.GPIO_Pin = GPIO_Pin_9;
	led.GPIO_Speed = GPIO_Speed_50MHz;
	if(mode == DHT_OUT)
	{
		led.GPIO_Mode = GPIO_Mode_Out_OD;
	}
	else
	{
		led.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	}
	GPIO_Init(GPIOC,&led);

}


float Hum = 0;//湿度
float Tem = 0;//温度
int hum = 0;
int tem = 0;

/* One 16px icon and integer reading, right-aligned with a 10px margin. */
static void DHT_DrawReading(u16 y,u8 value,const u8 *icon)
{
    char text[5]; /* ':' + up to three digits from one DHT11 byte + NUL. */
    u16 x,pixel;
    sprintf(text,":%u",(unsigned int)value);
    x = LCD_W - 10 - 16 - strlen(text) * 8;
    /* Clear the full field so a shorter value leaves no old icon or digits. */
    LCD_Fill(LCD_W - 10 - 16 - 4 * 8,y,LCD_W - 10,y + 16,UI_BACKGROUND);
    LCD_Address_Set(x,y,x + 15,y + 15);
    for(pixel = 0; pixel < 256; pixel++)
        LCD_WR_DATA((icon[pixel / 8] & (0x80 >> (pixel % 8))) ? UI_TEXT : UI_BACKGROUND);
    LCD_ShowString(x + 16,y,(const u8*)text,UI_TEXT,UI_BACKGROUND,16,0);
}

u8 GET_DHTDATA(void)
{
	uint16_t cout = 0;
	uint8_t i = 0;
	uint8_t data[5] = {0};
	//1.起始信号
	DHT_Config(DHT_OUT);
	DHT_L;
	Delay_ms(20);
	DHT_H;
	DHT_Config(DHT_IN);
	//2.响应信号
	while(DHT_DATA == 1) //等待低电平到来
	{
		Delay_usnop(1);
		cout++;
		if(cout>100)
		{
			return 1;
		}
	}
	cout = 0;
	while(DHT_DATA == 0) //等待高电平到来
	{
		Delay_usnop(1);
		cout++;
		if(cout>100)
		{
			return 2;
		}
	}
	//接收数据
	for(i=0;i<40;i++)
	{
		 cout = 0;
		 while(DHT_DATA == 1) //等待低电平到来
		{
			Delay_usnop(1);
			cout++;
			if(cout>100)
			{
				return 3;
			}
		}
		cout = 0;
		while(DHT_DATA == 0) //等待高电平到来
		{
			Delay_usnop(1);
			cout++;
			if(cout>100)
			{
				return 4;
			}
		}
		Delay_usnop(30);
		if(DHT_DATA == 1)
		{
			data[i/8] |= 0x1<<(7-i%8);
		}
		else
		{
			data[i/8] &= ~(0x1<<(7-i%8));
		}
	
	}
	if(data[0]+data[1]+data[2]+data[3] == data[4])
	{
		 Hum = data[0]+data[1]/10.0;
		 Tem = data[2]+data[3]/10.0;
		 hum = data[0];
		 tem = data[2];
		 if(mode == 0) //主界面显示温湿度数据
		 {
				printf("Hum:%.1f  Tem:%.1f\r\n",Hum,Tem);
				DHT_DrawReading(100,(u8)tem,environment_temperature);
				DHT_DrawReading(120,(u8)hum,environment_humidity);
		 }

		return 0;
	}
	else
	{
		printf("DHT11失败\r\n");
		return 6;
	}
}




#include "blu.h"
#include "stdio.h"
#include "string.h"
#include "led.h"
#include "rtc.h"
uint8_t blueBuff[30] = {0};
volatile uint8_t recvCount = 0;
volatile uint8_t recvflag = 0;
static volatile uint8_t recvOverflow = 0;

void USART2_IRQHandler(void)
{
	uint8_t data = 0;
	if(USART_GetITStatus(USART2,USART_IT_RXNE) == 1)
	{
		USART_ClearITPendingBit(USART2,USART_IT_RXNE);
		data = USART2->DR;
		USART1->DR = data;//数据回显
		if(recvflag == 0)
		{
			if(recvCount < sizeof(blueBuff)) blueBuff[recvCount++] = data;
			else recvOverflow = 1;
		}
	}
	if(USART_GetITStatus(USART2,USART_IT_IDLE) == 1)
	{
		data = USART2->SR;
		data = USART2->DR;
		recvflag = 1;
	}	
}


uint8_t BluValue = 0;
uint8_t viewflag = 0;
int y, m1, d, h, mi, s;
void Blue_Analysis(void)
{
	if(recvflag == 1)
	{
//		 parseTimeStr((char *)blueBuff,&y, &m1, &d, &h, &mi, &s);
			if(recvOverflow || recvCount < 11 || blueBuff[0] != 0xA5 ||
			   blueBuff[1] != 0xA5 || blueBuff[2] != 0x02) goto ERROR;
		  y = (blueBuff[4]<<8)+blueBuff[5];
			m1 = blueBuff[6];
			d = blueBuff[7];		
			h = blueBuff[8];
			mi = blueBuff[9];
			s = blueBuff[10];
            if(y < 1970 || y > 2099 || m1 < 1 || m1 > 12 ||
               d < 1 || d > 31 || h > 23 || mi > 59 || s > 59) goto ERROR;
            {
                static const uint8_t days[] = {31,28,31,30,31,30,31,31,30,31,30,31};
                uint8_t maxday = days[m1 - 1];
                if(m1 == 2 && (y % 4 == 0 && (y % 100 != 0 || y % 400 == 0))) maxday++;
                if(d > maxday) goto ERROR;
            }
		 nowtime2.tm_year = y-1900;
		 nowtime2.tm_mon = m1-1;
		 nowtime2.tm_mday = d;
		 nowtime2.tm_hour = h;
		 nowtime2.tm_min = mi;
		 nowtime2.tm_sec = s;
		 RTC_Adjust();
		//错误处理
		ERROR:
		memset(blueBuff, 0, sizeof(blueBuff));
		recvCount = 0;
		recvOverflow = 0;
		recvflag = 0; // Release the buffer only after cleanup.
	
	}
}



//串口2  PA2：TX   PA3:RX
void Blue_Config(void)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA,ENABLE);
	RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART2,ENABLE);
	//GPIO初始化
	GPIO_InitTypeDef us = {0};
	us.GPIO_Mode = GPIO_Mode_AF_PP;
	us.GPIO_Pin = GPIO_Pin_2;
	us.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA,&us);
	us.GPIO_Mode = GPIO_Mode_IN_FLOATING;
	us.GPIO_Pin = GPIO_Pin_3;
	GPIO_Init(GPIOA,&us);
	//串口2初始化
	USART_InitTypeDef US = {0};
	US.USART_BaudRate = 9600;
	US.USART_HardwareFlowControl = USART_HardwareFlowControl_None;
	US.USART_Mode = USART_Mode_Rx|USART_Mode_Tx;
	US.USART_Parity = USART_Parity_No;
	US.USART_StopBits = USART_StopBits_1;
	US.USART_WordLength = USART_WordLength_8b;
	USART_Init(USART2,&US);
	
	USART_ITConfig(USART2,USART_IT_RXNE,ENABLE);
	USART_ITConfig(USART2,USART_IT_IDLE,ENABLE);
	
	USART_Cmd(USART2,ENABLE);
	
	NVIC_EnableIRQ(USART2_IRQn);
	NVIC_SetPriority(USART2_IRQn,1);
}







//串口2 发送单个字节数据
void Usart2_SendDate(uint8_t data)
{
	USART_SendData(USART2, data);//库函数发送数据
	//等待发送完成
	while(USART_GetFlagStatus(USART2, USART_FLAG_TXE) == RESET)
	{}
}


//串口2 发送字符串
void Usart2_SendString(char str[])
{
	uint16_t i = 0;//定义了一个下标
	while(str[i] != '\0') 
	{
		Usart2_SendDate(str[i]);
		i++;
	}
}

void Usart2_SendBuff(uint8_t *buff, uint16_t len)
{
	for(int i=0; i<len; i++) {
		while(USART_GetFlagStatus(USART2, USART_FLAG_TC) == RESET)
		{}
		USART_SendData(USART2, buff[i]);
	}
}


//获取小程序下发时间
void Ble_SendNTPCmd(void)
{
	uint8_t timebuf[5] = {0xA5,0xA5,0x02,0x02,0x04};
	Usart2_SendBuff(timebuf, sizeof(timebuf));
}





void Blue_SendCMD(char cmd[])
{
	Usart2_SendString(cmd);
}



void Blue_SetName(char name[])
{
	char buff[32] = {0};
	sprintf(buff,"AT+NAME=%s", name);
	Usart2_SendString(buff);
}


//蓝牙上报数据到微信小程序
void Ble_SendSensorData(int heart,int t,int h,int step)
{
	uint8_t sendBuff[32] = {0xA5,0xA5,0x01,0x0A};
	sendBuff[4] = ((heart>>8)&0xFF);
	sendBuff[5] = (heart&0xFF);
	sendBuff[6] = ((t>>8)&0xFF);
	sendBuff[7] = (t&0xFF);	
	sendBuff[8] = ((h>>8)&0xFF);
	sendBuff[9] = (h&0xFF);	
	sendBuff[10] = ((step>>8)&0xFF);
	sendBuff[11] = (step&0xFF);	
	uint8_t check = 0;
	for(int i=2; i<12; i++) {
		check+=sendBuff[i];
	}
	sendBuff[12] = check;
	Usart2_SendBuff(sendBuff, 13);
}



#include <string.h>
#include <ctype.h>
#include <stdlib.h>
/**
 * @brief 解析14位时间字符串 YYYYMMDDHHMMSS，附带时间范围合法性校验
 * @param str 输入字符串，例如 "20261109221730"
 * @param year 输出年
 * @param month 输出月
 * @param day 输出日
 * @param hour 输出时
 * @param minute 输出分
 * @param second 输出秒
 * @return 0成功
 *         -1：空指针或长度错误
 *         -2：包含非数字字符
 *         -3：时间数值不合法（月/日/时/分/秒越界）
 */
int parseTimeStr(const char *str, int *year, int *month, int *day, int *hour, int *minute, int *second)
{
    if (str == NULL || strlen(str) != 14)
    {
        return -1;
    }

    // 校验全部字符都是数字
    for (int i = 0; i < 14; i++)
    {
        if (!isdigit((unsigned char)str[i]))
        {
            return -2;
        }
    }

    char buf[5] = {0};
		char buf1[5] = {0};
		char buf2[5] = {0};
		char buf3[5] = {0};
		char buf4[5] = {0};
		char buf5[5] = {0};
		
    // 年 0~3
    strncpy(buf, str, 4);
    *year = atoi(buf);

    // 月 4~5
    strncpy(buf1, str + 4, 2);
    *month = atoi(buf1);

    // 日 6~7
    strncpy(buf2, str + 6, 2);
    *day = atoi(buf2);

    // 时 8~9
    strncpy(buf3, str + 8, 2);
    *hour = atoi(buf3);

    // 分 10~11
    strncpy(buf4, str + 10, 2);
    *minute = atoi(buf4);

    // 秒 12~13
    strncpy(buf5, str + 12, 2);
    *second = atoi(buf5);

    // 时间范围校验
    if (*month < 1 || *month > 12)
        return -3;
    if (*day < 1 || *day > 31)
        return -3;
    if (*hour < 0 || *hour > 23)
        return -3;
    if (*minute < 0 || *minute > 59)
        return -3;
    if (*second < 0 || *second > 59)
        return -3;

    return 0;
}






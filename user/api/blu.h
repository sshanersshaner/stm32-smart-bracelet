#ifndef __BLU_H
#define __BLU_H

#include "stm32f10x.h"


extern uint8_t BluValue;
extern uint8_t mode;
void Usart2_SendBuff(uint8_t *buff, uint16_t len);
void Blue_Config(void);
void Blue_SendCMD(char cmd[]);
void Blue_SetName(char name[]);
void Blue_Set(void);
void Blue_Analysis(void);
void Ble_SendNTPCmd(void);
void Ble_SendSensorData(int heart,int t,int h,int step);
void Usart2_SendString(char str[]);
int parseTimeStr(const char *str, int *year, int *month, int *day, int *hour, int *minute, int *second);
#endif

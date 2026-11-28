#include "adc.h"

/*12位AD ，由于心率信号采集只需要10位精度，所以AD采样值右移2位
 * 数字量化范围0-1024
 */
 
//初始化ADC1_IN1  PA1
void Adc_Init(void)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA,ENABLE);
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_ADC1,ENABLE);
	//GPIO的初始化
	GPIO_InitTypeDef ad = {0};
	ad.GPIO_Mode = GPIO_Mode_AIN;//模拟输入
	ad.GPIO_Pin = GPIO_Pin_1;
	ad.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOA,&ad);
	//ADC时钟配置不超过14MHZ
	RCC_ADCCLKConfig(RCC_PCLK2_Div6);
	//ADC的初始化
	ADC_InitTypeDef AD = {0};
	AD.ADC_ContinuousConvMode = DISABLE; //不连续
	AD.ADC_DataAlign = ADC_DataAlign_Right;//右对齐
	//定时器3外部触发
	AD.ADC_ExternalTrigConv = ADC_ExternalTrigConv_T3_TRGO;
	AD.ADC_Mode = ADC_Mode_Independent; //独立模式
	AD.ADC_NbrOfChannel = 1; //通道个数
	AD.ADC_ScanConvMode = DISABLE;//间断模式
	ADC_Init(ADC1,&AD);
	//使能外部触发
	ADC_ExternalTrigConvCmd(ADC1,ENABLE);
	//ADC的通道配置
	ADC_RegularChannelConfig(ADC1,ADC_Channel_1,1,ADC_SampleTime_1Cycles5);
	//ADC使能
	ADC_Cmd(ADC1,ENABLE);
	//ADC校准
	ADC_ResetCalibration(ADC1);//复位校准寄存器
	while(ADC_GetResetCalibrationStatus(ADC1));
	ADC_StartCalibration(ADC1);//开始校准
	while(ADC_GetCalibrationStatus(ADC1));//等待校准完成
}

 


























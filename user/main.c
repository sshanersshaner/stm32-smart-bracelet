#include "main.h"
void Main_word(void); //标题动画
void Show_view1(void);//心率界面
void Show_view2(void);//时钟界面
short ax,ay,az;
uint8_t mode = 0;//模式切换
int main()
{
	JTAG_SWD_Config();//关闭JTAG功能，打开SWD功能
	Delay_Config();   //延时初始化
	Uart1_Config();
	Led_Init(); //LED初始化函数调用
	Key_Init();//按键初始化函数调用
	LCD_Init();//屏幕显示函数
	LCD_DrawUiFrame(); // Draw before waiting for peripheral initialization.
	Rtc_Config();//RTC初始化函数
	Sensor_Init();//心率监测
	if(MPU_Init() == 0)
	{
		printf("MPU6050初始化成功\r\n");
	}
	else
	{
		printf("MPU6050初始化失败\r\n");
	}
	CountStepInit();//MPU6050算法初始化
	Blue_Config(); //蓝牙初始化
	LCD_DrawUiFrame();
	
	
	
	LCD_ShowChinese(10,8,(u8*)"郑州轻工业",UI_SCHOOL,UI_BACKGROUND,16,0);
	LCD_ShowChinese(10,50,(u8*)"第",UI_GROUP,UI_BACKGROUND,16,0);
	LCD_ShowString(26,50,(const u8*)"15",UI_GROUP,UI_BACKGROUND,16,0);
	LCD_ShowChinese(42,50,(u8*)"组",UI_GROUP,UI_BACKGROUND,16,0);
	LCD_ShowChinese(10,70,(u8*)"瀚",UI_TEXT,UI_BACKGROUND,16,0);
	LCD_ShowChinese(10,86,(u8*)"骏",UI_TEXT,UI_BACKGROUND,16,0);
	LCD_ShowChinese(10,102,(u8*)"鹏",UI_TEXT,UI_BACKGROUND,16,0);
	LCD_ShowChinese(10,118,(u8*)"文",UI_TEXT,UI_BACKGROUND,16,0);
	uint8_t Keyflag = 0;//承接按键检测函数的返回值
    Blue_SetName("hsjjkxmhk"); //改蓝牙名字
	while(1)
	{
		if(keytime >= 10)
		{
			Keyflag = Key_GetValue();
			switch(Keyflag)
			{
				case 1:
					if(mode != 1) { HeartSound_SetPage(0); mode = 1; Show_view2(); }
					Ble_SendNTPCmd();
					break;
				case 2:
					if(mode != 2) { mode = 2; Show_view1(); }
                    else { HeartSound_Toggle(); Sensor_DrawSoundIcon(); }
					break;
			}
			keytime = 0;
		}
		Blue_Analysis(); //蓝牙数据解析，时间校验
		if(mode == 1) //按键1进入时间界面
		{
			Display_Time();//显示年月日时分秒
			Display_Dial();//显示表
		}
		if(mode == 2) //按键2进入心率检测界面
		{
			Sensor();
		}
		if(mode == 0)
		{
			Main_word();
		}
		if(viewtime1 >= 10) //计步
		{
			MPU_Get_Accelerometer(&ax,&ay,&az);
			CountStep(ax,ay,az);
			viewtime1 = 0;
		}
		if(ledtime >= 2000)
		{
			LED1_TOGGLE;
			LED2_TOGGLE;
			LED3_TOGGLE;
			GET_DHTDATA(); //DHT11
			ledtime = 0;
		}
		//5s上传一次蓝牙数据
		if(sendtime >= 5000)
		{
			Ble_SendSensorData(BPM,tem,hum,StepCount1);
			sendtime = 0;
		}
	}
}


void Main_word(void)
{
	enum { TITLE_CHAR_COUNT = 6, TITLE_CHAR_MS = 600, TITLE_STAGGER_MS = 100,
		TITLE_DRAW_MS = 1100, TITLE_HOLD_MS = 3000, TITLE_CYCLE_MS = TITLE_DRAW_MS + TITLE_HOLD_MS + TITLE_DRAW_MS + 1 };
	static const u8 title[] = "智能手环系统";
	static u32 lastTime = 0;
	static u32 cycleTime = 0;
	static u8 drawnRows[TITLE_CHAR_COUNT] = {0};
	static u8 erasedRows[TITLE_CHAR_COUNT] = {0};
	static u8 initialized = 0;
	u32 now = runtime;
	u32 delta;
	u32 phaseTime;
	u32 characterTime;
	u8 dueRows;
	u8 i;
	u8 row;

	if(!initialized)
	{
		lastTime = now;
		initialized = 1;
		return;
	}
	delta = now - lastTime;
	if(delta == 0) return;
	lastTime = now;

	if(delta >= TITLE_CYCLE_MS - cycleTime)
	{
		delta -= TITLE_CYCLE_MS - cycleTime;
		delta %= TITLE_CYCLE_MS;
		for(i = 0; i < TITLE_CHAR_COUNT; i++)
		{
			for(row = erasedRows[i]; row < drawnRows[i]; row++)
				LCD_ShowChinese16x16Row(10 + i * 16, 28, &title[i * 2],
					UI_BACKGROUND, UI_BACKGROUND, row);
		}
		memset(drawnRows, 0, sizeof(drawnRows));
		memset(erasedRows, 0, sizeof(erasedRows));
		cycleTime = delta;
	}
	else
	{
		cycleTime += delta;
	}

	if(cycleTime <= TITLE_DRAW_MS)
	{
		for(i = 0; i < TITLE_CHAR_COUNT; i++)
		{
			if(cycleTime < (u32)i * TITLE_STAGGER_MS) continue;
			characterTime = cycleTime - (u32)i * TITLE_STAGGER_MS;
			dueRows = characterTime >= TITLE_CHAR_MS ? 16 :
				(u8)(characterTime / (TITLE_CHAR_MS / 16));
			while(drawnRows[i] < dueRows)
			{
				LCD_ShowChinese16x16Row(10 + i * 16, 28, &title[i * 2],
						UI_TEXT, UI_BACKGROUND, drawnRows[i]);
				drawnRows[i]++;
			}
		}
	}
	else if(cycleTime >= TITLE_DRAW_MS + TITLE_HOLD_MS)
	{
		phaseTime = cycleTime - TITLE_DRAW_MS - TITLE_HOLD_MS;
		for(i = 0; i < TITLE_CHAR_COUNT; i++)
		{
			if(phaseTime < (u32)i * TITLE_STAGGER_MS) continue;
			characterTime = phaseTime - (u32)i * TITLE_STAGGER_MS;
			dueRows = characterTime >= TITLE_CHAR_MS ? 16 :
				(u8)(characterTime / (TITLE_CHAR_MS / 16));
			while(erasedRows[i] < dueRows)
			{
				LCD_ShowChinese16x16Row(10 + i * 16, 28, &title[i * 2],
						UI_BACKGROUND, UI_BACKGROUND, erasedRows[i]);
				erasedRows[i]++;
			}
		}
	}
}


//心率界面
void Show_view1(void)
{
    HeartSound_SetPage(0);
    LCD_DrawUiFrame();
    Sensor_Enter();
    Sensor();
    HeartSound_SetPage(1);
}

//时钟界面
void Show_view2(void)
{
    LCD_DrawClockFrame();
    Display_Reset();
    Display_Time();
    Display_Dial();
}

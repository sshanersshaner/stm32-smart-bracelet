#include "led.h"

//LED灯初始化函数  BEEP PA6
void Led_Init(void)
{
	//开时钟
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOC,ENABLE);
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA,ENABLE);
	//GPIO的配置
	GPIO_InitTypeDef led = {0};
	led.GPIO_Mode = GPIO_Mode_Out_PP;//通用推挽输出
	led.GPIO_Pin = GPIO_Pin_0|GPIO_Pin_1|GPIO_Pin_2;
	led.GPIO_Speed = GPIO_Speed_50MHz;
	GPIO_Init(GPIOC,&led);
	led.GPIO_Pin = GPIO_Pin_6;
	BEEP(0); // Preload the inactive level before enabling PA6 output.
	GPIO_Init(GPIOA,&led);
	//关灯
	LED1(0);LED2(0);LED3(0);
}

static volatile u8 heartSoundPage = 0;
static volatile u8 heartSoundMuted = 0;
static volatile u8 heartSoundTicks = 0;
static volatile u16 heartSoundIntroTicks = 0;

void HeartSound_SetPage(u8 active)
{
    u32 interruptMask = __get_PRIMASK();
    __disable_irq();
    u8 entering = active && !heartSoundPage;
    if(active && heartSoundPage)
    {
        __set_PRIMASK(interruptMask);
        return;
    }
    heartSoundPage = active != 0;
    heartSoundTicks = 0;
    heartSoundIntroTicks = entering && !heartSoundMuted ? 300 : 0;
    BEEP(heartSoundIntroTicks != 0);
    __set_PRIMASK(interruptMask);
}

void HeartSound_Toggle(void)
{
    u32 interruptMask = __get_PRIMASK();
    __disable_irq();
    heartSoundMuted = !heartSoundMuted;
    heartSoundTicks = 0;
    heartSoundIntroTicks = !heartSoundMuted && heartSoundPage ? 300 : 0;
    BEEP(heartSoundIntroTicks != 0);
    __set_PRIMASK(interruptMask);
}

u8 HeartSound_IsMuted(void)
{
    return heartSoundMuted;
}

/* Both event and duration countdown run in the existing 2ms sensor ISR. */
void HeartSound_OnBeat(void)
{
    if(heartSoundPage && !heartSoundMuted && !heartSoundIntroTicks)
    {
        heartSoundTicks = HEART_BEEP_MS / 2;
        BEEP(1);
    }
}

void HeartSound_Tick2ms(void)
{
    /* 300 x 2ms: ON 100, OFF 100, repeated three times.
     * The final 100ms silence is part of the confirmation sequence. */
    if(heartSoundIntroTicks)
    {
        heartSoundIntroTicks--;
        BEEP(heartSoundIntroTicks && ((300 - heartSoundIntroTicks) / 50) % 2 == 0);
        return;
    }
    if(heartSoundTicks && --heartSoundTicks == 0)
    {
        BEEP(0);
    }
}

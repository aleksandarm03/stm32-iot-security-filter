/**
 * w5500_port.h
 *
 * "Lepak" izmedju STM32 HAL SPI drajvera i WIZnet ioLibrary_Driver-a.
 * ioLibrary ocekuje da mu se registruju 4 callback funkcije preko
 * reg_wizchip_cs_cbfunc() i reg_wizchip_spi_cbfunc() (videti wizchip_conf.h).
 *
 * Pretpostavlja se da su u CubeMX-u definisani:
 *   - hspi1 (SPI1 handle, generise se automatski u main.c)
 *   - W5500_CS_GPIO_Port / W5500_CS_Pin   (User Label: W5500_CS)
 *   - W5500_RST_GPIO_Port / W5500_RST_Pin (User Label: W5500_RST)
 */

#ifndef W5500_PORT_H
#define W5500_PORT_H

#include "stm32f4xx_hal.h"
#include <stdint.h>

/* Mrezni parametri filtera - prilagoditi IoT-LAB mrezi iz rada */
extern uint8_t FILTER_MAC[6];
extern uint8_t FILTER_IP[4];
extern uint8_t FILTER_SUBNET[4];
extern uint8_t FILTER_GW[4];

void W5500_HardReset(void);
void W5500_Init(SPI_HandleTypeDef *hspi);

#endif /* W5500_PORT_H */

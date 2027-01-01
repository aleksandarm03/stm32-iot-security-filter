/**
 * w5500_port.c
 *
 * Implementacija CS kontrole i SPI bajt-transfera koje ioLibrary_Driver
 * poziva preko registrovanih callback-ova. Ovo je jedini fajl koji
 * direktno dodiruje HAL SPI - sve iznad (socket.c iz WIZnet biblioteke)
 * radi preko apstraktnog W5500 API-ja.
 */
#include "main.h"
#include "w5500_port.h"
#include "wizchip_conf.h"   /* iz WIZnet ioLibrary_Driver/Ethernet */
#include "w5500.h"          /* iz WIZnet ioLibrary_Driver/Ethernet/w5500 */

/* ---- Prilagodi ako si u CubeMX-u nazvao pinove drugacije ---- */
#define CS_PORT   W5500_CS_GPIO_Port
#define CS_PIN    W5500_CS_Pin
#define RST_PORT  W5500_RST_GPIO_Port
#define RST_PIN   W5500_RST_Pin

static SPI_HandleTypeDef *s_hspi;

/* Proizvoljna lokalna MAC adresa (bit "locally administered" mora biti setovan,
   sto ovde jeste - 0x02 kao prvi bajt) */
uint8_t FILTER_MAC[6] = {0x02, 0x08, 0xDC, 0x11, 0x22, 0x33};
uint8_t FILTER_IP[4]     = {192, 168, 60, 50}; // Nova IP adresa filtera na eth0
uint8_t FILTER_SUBNET[4] = {255, 255, 255, 0};
uint8_t FILTER_GW[4]     = {192, 168, 60, 1};  // Sada je Gateway Jetsonov eth0 port

static void cs_select(void)   { HAL_GPIO_WritePin(CS_PORT, CS_PIN, GPIO_PIN_RESET); }
static void cs_deselect(void) { HAL_GPIO_WritePin(CS_PORT, CS_PIN, GPIO_PIN_SET); }

static uint8_t spi_read_byte(void)
{
    uint8_t tx = 0xFF, rx = 0x00;
    HAL_SPI_TransmitReceive(s_hspi, &tx, &rx, 1, HAL_MAX_DELAY);
    return rx;
}

static void spi_write_byte(uint8_t b)
{
    uint8_t rx;
    HAL_SPI_TransmitReceive(s_hspi, &b, &rx, 1, HAL_MAX_DELAY);
}

/* Burst varijante - ubrzavaju transfer vecih paketa (optimizovano) */
static void spi_read_burst(uint8_t *buf, uint16_t len)
{
    /* HAL_SPI_Receive interno generiše dummy taktove i prima podatke odjednom */
    HAL_SPI_Receive(s_hspi, buf, len, HAL_MAX_DELAY);
}

static void spi_write_burst(uint8_t *buf, uint16_t len)
{
    /* HAL_SPI_Transmit šalje ceo niz bajtova u jednom cugu preko hardvera */
    HAL_SPI_Transmit(s_hspi, buf, len, HAL_MAX_DELAY);
}

void W5500_HardReset(void)
{
    HAL_GPIO_WritePin(RST_PORT, RST_PIN, GPIO_PIN_RESET);
    HAL_Delay(5);
    HAL_GPIO_WritePin(RST_PORT, RST_PIN, GPIO_PIN_SET);
    HAL_Delay(50); /* W5500 datasheet: min 50ms posle reset-a pre pristupa registrima */
}

void W5500_Init(SPI_HandleTypeDef *hspi)
{
    s_hspi = hspi;

    cs_deselect();
    W5500_HardReset();

    /* Registracija callback-ova kod ioLibrary-ja */
    reg_wizchip_cs_cbfunc(cs_select, cs_deselect);
    reg_wizchip_spi_cbfunc(spi_read_byte, spi_write_byte);
    reg_wizchip_spiburst_cbfunc(spi_read_burst, spi_write_burst);

    /* W5500: 16 KB RX + 16 KB TX. Soketi 0/1 = brava (2 KB), 2/3 = kamera (4 KB). */
    uint8_t rx_tx_sizes[8] = {2, 2, 4, 4, 1, 1, 1, 1};
    wizchip_init(rx_tx_sizes, rx_tx_sizes);

    wiz_NetInfo net_info = {
            .mac  = {FILTER_MAC[0], FILTER_MAC[1], FILTER_MAC[2], FILTER_MAC[3], FILTER_MAC[4], FILTER_MAC[5]},
            .ip   = {FILTER_IP[0], FILTER_IP[1], FILTER_IP[2], FILTER_IP[3]},
            .sn   = {FILTER_SUBNET[0], FILTER_SUBNET[1], FILTER_SUBNET[2], FILTER_SUBNET[3]},
            .gw   = {FILTER_GW[0], FILTER_GW[1], FILTER_GW[2], FILTER_GW[3]},
            .dns  = {0, 0, 0, 0},
            .dhcp = NETINFO_STATIC
        };
    wizchip_setnetinfo(&net_info);

}

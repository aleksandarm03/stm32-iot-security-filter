CC ?= cc
SRC = ../stm-network-filter/Core
CFLAGS = -std=c11 -Wall -Wextra -Werror -g -fsanitize=address,undefined -I$(SRC)/Inc

test: test_filter
	./test_filter

test_filter: test_filter.c $(SRC)/Src/request_check.c $(SRC)/Src/replay_filter.c
	$(CC) $(CFLAGS) $^ -o $@

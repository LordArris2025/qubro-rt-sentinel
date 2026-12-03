# Qubro RT-Sentinel - /dev/sentinel resource manager build
#
#   source ~/qnx800/qnxsdp-env.sh      # sets QNX_HOST / QNX_TARGET / PATH
#   make                               # x86_64 (default, QEMU on x86 host)
#   make ARCH=aarch64                  # aarch64le target
#   make clean
#
# Override CC_VARIANT if your SDP names the compiler variant differently
# (check with: qcc -V).

ARCH ?= x86_64

ifeq ($(ARCH),x86_64)
  CC_VARIANT ?= gcc_ntox86_64
else ifeq ($(ARCH),aarch64)
  CC_VARIANT ?= gcc_ntoaarch64le
else
  $(error Unsupported ARCH '$(ARCH)' (use x86_64 or aarch64))
endif

ifndef QNX_TARGET
  $(error QNX_TARGET is not set - run: source ~/qnx800/qnxsdp-env.sh)
endif
ifndef QNX_HOST
  $(error QNX_HOST is not set - run: source ~/qnx800/qnxsdp-env.sh)
endif

CC       := qcc
BUILD    := build/$(ARCH)
TARGET   := $(BUILD)/sentinel_resmgr
SRC      := src/sentinel_resmgr.c
OBJ      := $(BUILD)/sentinel_resmgr.o

CFLAGS   := -V$(CC_VARIANT) -std=gnu11 -O2 -Wall -Wextra -Wno-unused-parameter
LDFLAGS  := -V$(CC_VARIANT)
LDLIBS   := -lsocket

.PHONY: all clean info
all: $(TARGET)

$(BUILD):
	mkdir -p $(BUILD)

$(OBJ): $(SRC) | $(BUILD)
	$(CC) $(CFLAGS) -c $< -o $@

$(TARGET): $(OBJ)
	$(CC) $(LDFLAGS) $^ -o $@ $(LDLIBS)
	@echo "built $@"

info:
	@echo "ARCH=$(ARCH) CC_VARIANT=$(CC_VARIANT)"
	@echo "QNX_HOST=$(QNX_HOST)"
	@echo "QNX_TARGET=$(QNX_TARGET)"

clean:
	rm -rf build

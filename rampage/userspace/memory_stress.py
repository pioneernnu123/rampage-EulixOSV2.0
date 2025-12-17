import psutil
import time
import sys
import os

# ================= 配置区域 =================
# 目标内存占用率 (达到这个百分比后停止申请并保持)
TARGET_PERCENT = 92.0  
# 每次申请的块大小 (100MB)，太大容易直接崩，太小速度慢
CHUNK_SIZE = 100 * 1024 * 1024 
# ===========================================

def occupy_memory():
    # 用于存放垃圾数据，防止被 Python 垃圾回收机制回收
    dummy_buffer = [] 
    
    print(f"[*] 开始执行内存施压程序...")
    print(f"[*] 目标占用率: {TARGET_PERCENT}%")
    print(f"[*] 按 Ctrl+C 可以随时释放内存并退出")
    print("-" * 40)

    try:
        while True:
            # 获取当前内存信息
            mem = psutil.virtual_memory()
            current_percent = mem.percent
            
            # 打印当前状态
            # \r 可以让打印在同一行刷新，看起来更直观
            sys.stdout.write(f"\r[+] 当前内存占用: {current_percent}% | 已缓存块数: {len(dummy_buffer)}")
            sys.stdout.flush()

            # 如果超过目标，就停止申请，进入保持状态
            if current_percent >= TARGET_PERCENT:
                print("\n\n[!] 已达到目标内存水位！")
                print(f"[*] 现在系统内存压力很大，请在另一个终端运行你的 auto_inject.py 进行测试。")
                print("[*] 正在保持内存占用 (按 Ctrl+C 结束)...")
                
                # 死循环挂起，保持内存不被释放
                while True:
                    time.sleep(1)

            # 如果还没到目标，继续申请内存
            try:
                # 申请一块 100MB 的内存
                # 使用 bytearray 是比较实在的占用方式
                new_chunk = bytearray(CHUNK_SIZE)
                # 必须把它存到列表里，保留引用，否则会被立即回收
                dummy_buffer.append(new_chunk)
                
                # 稍微睡一下，给系统喘息时间，防止瞬间卡死
                time.sleep(0.1) 
            except MemoryError:
                print("\n[!] 物理内存耗尽，无法申请更多内存！")
                break

    except KeyboardInterrupt:
        print("\n\n[*] 接收到停止指令，正在释放内存...")
        # 清空列表，Python 的 GC 会自动回收内存
        dummy_buffer = []
        print("[*] 内存已释放。程序退出。")

if __name__ == "__main__":
    occupy_memory()

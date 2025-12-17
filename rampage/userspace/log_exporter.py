import sys
import re
import argparse
from prometheus_client import start_http_server, Counter, Gauge

# ==========================================
# 1. 定义 Prometheus 指标
# ==========================================

# 记录 bad frame 警告
kernel_warning_counter = Counter(
    'kernel_warning',
    'Kernel warning information',
    ['pfn', 'warning_type']
)

# 记录 Tested 帧数
num_tested_gauge = Gauge('num_tested', 'Number of tested frames')

# ==========================================
# 2. 解析逻辑
# ==========================================

def process_line(line):
    """
    解析单行日志并更新指标
    """
    line = line.strip()
    if not line:
        return

    # 调试打印，方便你看是否抓到了数据 (正式运行时可以注释掉)
    # print(f"Received: {line}")

    # -----------------------------------------------------------
    # 匹配模式 A: [WARNING] bad frame at pfn 000aa825 (no serdev)
    # -----------------------------------------------------------
    # 正则逻辑: 找 "pfn " 后面的 16 进制数
    bad_frame_match = re.search(r"pfn ([0-9a-fA-F]+)", line)
    if "bad frame" in line and bad_frame_match:
        pfn_value = bad_frame_match.group(1)
        # print(f"-> Metrics Update: Bad Frame at {pfn_value}")
        kernel_warning_counter.labels(
            pfn=pfn_value, 
            warning_type="bad frame"
        ).inc()
        return

    # -----------------------------------------------------------
    # 匹配模式 B: Tested 4800 frames in 150s...
    # -----------------------------------------------------------
    # 正则逻辑: 找 "Tested " 和 " frames" 中间的数字
    tested_match = re.search(r"Tested (\d+) frames", line)
    if tested_match:
        tested_count = int(tested_match.group(1))
        # print(f"-> Metrics Update: Tested Count = {tested_count}")
        num_tested_gauge.set(tested_count)
        return

# ==========================================
# 3. 主程序 (监听管道输入)
# ==========================================

if __name__ == '__main__':
    # 配置端口参数
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8000, help="Port to expose metrics")
    args = parser.parse_args()

    # 1. 启动 HTTP 服务
    print(f"Starting Prometheus exporter on port {args.port}...")
    start_http_server(args.port)
    
    print("Listening on stdin (Pipe mode)...")

    try:
        # 2. 死循环：从标准输入(sys.stdin) 逐行读取
        # 程序会在这里等待，直到上游程序输出一行内容
        for line in sys.stdin:
            process_line(line)

    except KeyboardInterrupt:
        print("\nStopping exporter...")
    except Exception as e:
        print(f"Error: {e}")

# '''
# LZU DSLAB CHANGE
# Add this .py file to adapt to the RAMpage based 
# on memtester which is a open source tool using 
# to test for faulty memory subsystem.
# It is implemented on EulixOS for RISC-V64.
# '''
# from tester.scanner_baseclass import ScannerBaseclass
# import subprocess
# '''
# def run_memtester(size_mb=10, loops=1):
#     print(f"[wrapper] Calling memtester: size={size_mb}MB, loops={loops}")
#     result = subprocess.run(
#         ["/usr/local/bin/memtester", f"{size_mb}M", str(loops)],
#         stdout=subprocess.PIPE,
#         stderr=subprocess.STDOUT
#     )
#     print("[wrapper] memtester finished, output:")
#     print(result.stdout.decode())
#     return result.returncode == 0
#     '''

# class MemtesterWrapper(ScannerBaseclass):
#     @staticmethod
#     def name():
#         return "memtester (external tool)"

#     @staticmethod
#     def shortname():
#         return "memtester"

#     def __init__(self, reporting, extra_args=""):
#         super().__init__(reporting)

#         # 将字符串 "--arg value 123" 转换为 ["--arg", "value", "123"]
#         if isinstance(extra_args, str):
#             self.extra_args = extra_args.split()
#         else:
#             self.extra_args = extra_args

#     def test(self, region, offset, length, physaddr):
#         size_mb = max(length // (1024 * 1024), 1)
#         loops = 1

#         try:
#             cmd = ["/usr/local/bin/memtester", f"{size_mb}M", str(loops)]
#             cmd += self.extra_args

#             subprocess.run(cmd,
#                            stdout=subprocess.PIPE,
#                            stderr=subprocess.PIPE,
#                            check=True)

#         except subprocess.CalledProcessError:
#             return [offset]

#         return []


# # Register into the frame
# ScannerBaseclass.register(MemtesterWrapper)
'''
LZU DSLAB CHANGE
Add this .py file to adapt to the RAMpage based 
on memtester which is a open source tool using 
to test for faulty memory subsystem.
It is implemented on EulixOS for RISC-V64.
'''
from tester.scanner_baseclass import ScannerBaseclass
import subprocess
import time  # 引入时间模块，用于在日志中打时间戳

# 定义 memtester 专属日志文件的路径
MEMTESTER_LOG_PATH = "/root/rampage/userspace/memtester_execution_details.log"

class MemtesterWrapper(ScannerBaseclass):
    @staticmethod
    def name():
        return "memtester (external tool)"

    @staticmethod
    def shortname():
        return "memtester"

    def __init__(self, reporting, extra_args=""):
        super().__init__(reporting)

        # 将字符串 "--arg value 123" 转换为 ["--arg", "value", "123"]
        if isinstance(extra_args, str):
            self.extra_args = extra_args.split()
        else:
            self.extra_args = extra_args

    def test(self, region, offset, length, physaddr):
        # 自动计算大小
        size_mb = max(length // (1024 * 1024), 1)
        loops = 1

        cmd = ["/usr/local/bin/memtester"]
        
        cmd += self.extra_args
        
        cmd.append(f"{size_mb}M")
        cmd.append(str(loops))          

        try:
            # 以“追加模式 (append)”打开日志文件
            # 这样每次运行不会覆盖之前的记录，而是接着写
            with open(MEMTESTER_LOG_PATH, "a") as log_file:
                
                # 在执行前写入一个分割头，方便你在日志里区分是哪一次运行
                header = f"\n{'='*20} Run at {time.strftime('%Y-%m-%d %H:%M:%S')} {'='*20}\n"
                header += f"Command: {' '.join(cmd)}\n"
                log_file.write(header)
                log_file.flush() # 确保头信息先写入硬盘

                # 执行命令
                # stdout=log_file: 标准输出直接写入文件
                # stderr=subprocess.STDOUT: 错误输出合并到标准输出，也写入同一个文件
                subprocess.run(cmd,
                               stdout=log_file,
                               stderr=subprocess.STDOUT,
                               check=True)

        except subprocess.CalledProcessError:
            # 如果 check=True 抛出异常，说明 memtester 返回了非0值（发现了错误）
            # 虽然报错了，但 memtester 的输出内容已经自动写入到 log_file 中了
            # 所以这里我们只需要告诉上层“这里有错”即可
            
            # 可选：在主控制台打印一句提示，告诉用户去哪里看详情
            #print(f"!! Memtester found errors. See details in {MEMTESTER_LOG_PATH}")
            
            return [offset]

        #except OSError as e:
            #print(f"Error opening log file or running command: {e}")
            #return []

        return []


# Register into the frame
ScannerBaseclass.register(MemtesterWrapper)

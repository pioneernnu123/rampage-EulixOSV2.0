#baoj
from tester.scanner_baseclass import ScannerBaseclass
import subprocess


# 定义 memtester 专属日志文件的路径


class NoInject(ScannerBaseclass):
    def __init__(self, reporting):
        '''
        Constructor
        reporting.report_bad_memory(bad_offset, expected_value, actual_value)
        '''
        self.reporting = reporting   
    @staticmethod
    def name():
        return "noinject (external tool)"

    @staticmethod
    def shortname():
        return "noinject"


    def test(self, region, offset, length, physaddr):
        #print("DEBUG: code version 2025 loaded!")
    
        try:
            # noinject 模式：不访问 region，不触发内部 ord()
            # 所以这里什么都不放
            pass
    
        except Exception as e:
            # 如果以后有人改了这里导致异常，至少会打印出来
            return [offset]
    
        # 始终返回空列表表示全部页面正常
        return []



# Register into the frame
ScannerBaseclass.register(NoInject)


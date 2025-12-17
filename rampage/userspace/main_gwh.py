#!/usr/bin/python
'''
This source code is distributed under the MIT License

Copyright (c) 2010, Jens Neuhalfen

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN
THE SOFTWARE.
'''

import kpage
import physmem
import status
import scheduling
import sys
import tester
import frame
from tester.scanner_baseclass import ScannerBaseclass

import time
from optparse import OptionParser

serial_available = True
try:
    import serial
except ImportError:
    serial_available = False


class PrintTestReporting:
    def report_bad_memory(self, bad_offset, expected_value, actual_value):
        print(
            "BAD memory, offset 0x%x : Expected/Got 0x%x/0x%x"
            % (bad_offset, expected_value, actual_value)
        )


class PrintSchedulerReporting:
    def __init__(self, chunksize, logfile, serdev):
        self.chunksize = chunksize
        self.enabled = chunksize != 0
        self.logfile = logfile
        self.serdev = serdev
        self.reset()

    def reset(self):
        self.frames_tested = 0
        self.frames_tested_c = 0
        self.start_of_measurement = time.time()
        self.start_of_chunk = self.start_of_measurement
        self.tested_frames = []
        if self.logfile is not None:
            with open(self.logfile, "a") as fd:
                fd.write("---log reset---\n")

    def report_good_frame(self, pfn):
        self.report_frame_tested(pfn)

    def report_bad_frame(self, pfn):
        if self.serdev:
            self.serdev.write("bad frame at pfn %08x\n" % pfn)
        else:
            print("[WARNING] bad frame at pfn %08x (no serdev)" % pfn)
        self.report_frame_tested(pfn)

    def report_frame_tested(self, pfn):
        self.frames_tested += 1
        self.frames_tested_c += 1
        self.tested_frames.append(pfn)
        if self.enabled and (self.frames_tested % self.chunksize) == 0:
            self.print_stats()

    def print_stats(self):
        seconds_since_start = time.time() - self.start_of_measurement
        seconds_since_start_c = time.time() - self.start_of_chunk

        if seconds_since_start_c > 0:
            fps = int(self.frames_tested / seconds_since_start) if seconds_since_start > 0 else 0
            fps_c = (
                int(self.frames_tested_c / seconds_since_start_c)
                if seconds_since_start_c > 0
                else 0
            )

            if self.logfile is not None:
                with open(self.logfile, "a") as fd:
                    fd.write(
                        "pass: %d frames %d seconds (%d fps) - chunk: %d frames %d seconds (%d fps)\n"
                        % (
                            self.frames_tested,
                            seconds_since_start,
                            fps,
                            self.frames_tested_c,
                            seconds_since_start_c,
                            fps_c,
                        )
                    )

            print(
                "Tested %d frames in %ds. fps=%d (this batch: %d in %d s: fps=%d)"
                % (
                    self.frames_tested,
                    seconds_since_start,
                    fps,
                    self.frames_tested_c,
                    seconds_since_start_c,
                    fps_c,
                )
            )
            self.frames_tested_c = 0
            self.start_of_chunk = time.time()

        # output list of tested frames to serial
        if self.serdev and self.tested_frames:
            self.tested_frames.sort()

            range_start = None
            prev_pfn = -2

            self.serdev.write("tested")

            for pfn in self.tested_frames:
                if pfn != prev_pfn + 1:
                    # new range
                    if range_start is not None:
                        self.serdev.write(" %08x-%08x" % (range_start, prev_pfn))
                    range_start = pfn
                prev_pfn = pfn

            if range_start is not None:
                # show the final range
                self.serdev.write(" %08x-%08x" % (range_start, prev_pfn))

            self.serdev.write("\n")

        self.tested_frames = []


def print_stats(config, timestamping, pageflags, logfile, serdev):
    global options

    num_tested = 0
    num_untested = 0
    num_untestable = 0

    total_claim_time = 0
    min_claim_time = None
    max_claim_time = 0

    total_last_test_timestamp = 0
    min_last_test_timestamp = None
    max_last_test_timestamp = 0

    num_errors = 0
    num_frames = config.get_record_count()
    num_nopage = 0
    num_recent = 0

    retest_limit = timestamping.timestamp() - timestamping.seconds_to_timestamp(
        options.retest_time
    )

    if serdev:
        serdev.write("calculating stats\n")

    for pfn in range(0, int(num_frames)):
        frame_stat = config[pfn]

        is_tested = (frame_stat.last_successful_test > 0) or (
            frame_stat.last_failed_test > 0
        )

        if is_tested:
            num_tested += 1

            if (
                frame_stat.last_successful_test > 0
                and (
                    min_last_test_timestamp is None
                    or frame_stat.last_successful_test < min_last_test_timestamp
                )
            ):
                min_last_test_timestamp = frame_stat.last_successful_test

            if frame_stat.last_successful_test > max_last_test_timestamp:
                max_last_test_timestamp = frame_stat.last_successful_test

            if (
                frame_stat.last_failed_test > 0
                and (
                    min_last_test_timestamp is None
                    or frame_stat.last_failed_test < min_last_test_timestamp
                )
            ):
                min_last_test_timestamp = frame_stat.last_failed_test

            if frame_stat.last_failed_test > max_last_test_timestamp:
                max_last_test_timestamp = frame_stat.last_failed_test

            total_last_test_timestamp += frame_stat.last_successful_test

            if (
                min_claim_time is None
                or frame_stat.last_claiming_time_jiffies < min_claim_time
            ):
                min_claim_time = frame_stat.last_claiming_time_jiffies

            if frame_stat.last_claiming_time_jiffies > max_claim_time:
                max_claim_time = frame_stat.last_claiming_time_jiffies

            total_claim_time += frame_stat.last_claiming_time_jiffies

            if getattr(frame_stat, "num_errors", 0) > 0:
                num_errors += 1

            # recently tested?
            last_test = max(
                frame_stat.last_successful_test, frame_stat.last_failed_test
            )
            if last_test > retest_limit:
                num_recent += 1

        else:
            if pageflags[pfn].any_set_in(1 << 32):
                num_untestable += 1
            elif not pageflags[pfn].any_set_in(1 << 20):
                num_untested += 1
            else:
                num_nopage += 1

    num_testable_frames = num_tested + num_untested

    message_lines = []
    message_lines.append(
        "%d (0x%x) testable frames, %d (0x%x) total frames:"
        % (int(num_testable_frames), int(num_testable_frames), int(num_frames), int(num_frames))
    )

    if num_testable_frames > 0:
        message_lines.append(
            "%8d tested          (%5.1f%%)"
            % (int(num_tested), (100.0 * num_tested / num_testable_frames))
        )
        message_lines.append(
            "%8d recently tested (%5.1f%%)"
            % (int(num_recent), (100.0 * num_recent / num_testable_frames))
        )
        message_lines.append(
            "%8d untested        (%5.1f%%)"
            % (int(num_untested), (100.0 * num_untested / num_testable_frames))
        )
    else:
        message_lines.append("No testable frames found")

    message_lines.append("%8d untestable" % int(num_untestable))
    message_lines.append("%8d nopage" % int(num_nopage))
    message_lines.append("%8d have seen errors" % int(num_errors))

    message = "\n".join(message_lines)

    if logfile is not None:
        with open(logfile, "a") as fd:
            fd.write("==== stats at %d ====\n" % time.time())
            fd.write(message + "\n")
            fd.write("^^^^ stats ^^^^\n")

    print()
    print(message)

    if num_tested > 0:
        avg_claim = total_claim_time // num_tested if num_tested > 0 else 0
        avg_ts = (
            total_last_test_timestamp // num_tested if num_tested > 0 else 0
        )
        print("\nFor tested frames, the following statistics have been calculated: ")
        print(
            "   Time it took to claim a frame (in jiffies) (min,max,avg) : %d, %d, %d"
            % (min_claim_time, max_claim_time, avg_claim)
        )
        print(
            "   Timestamp of last test (min,max,avg) : %s, %s, %s\n"
            % (
                timestamping.to_string(min_last_test_timestamp, "-"),
                timestamping.to_string(max_last_test_timestamp),
                timestamping.to_string(avg_ts),
            )
        )

    if serdev:
        serdev.write("starting test pass\n")

    return num_tested


def reset_all_frames_in_config(config_view, num_frames):
    """
    Reset ALL frames of the given configuration without closing mmap.
    """
    for idx in range(0, int(num_frames)):
        st = config_view[idx]
        st.last_successful_test = 0
        st.last_failed_test = 0
        if hasattr(st, "last_claiming_time_jiffies"):
            st.last_claiming_time_jiffies = 0
        if hasattr(st, "last_claiming_attempt"):
            st.last_claiming_attempt = 0
        if hasattr(st, "num_errors"):
            st.num_errors = 0
        if hasattr(st, "last_successful_claiming_method"):
            st.last_successful_claiming_method = 0


if __name__ == "__main__":
    usage = """This tool tests your computers memory. Be sure that the phys_mem module is loaded! Also, access to  `/proc/kpageflags`/`/proc/kpagecount` is needed
    usage: %prog [options]"""
    parser = OptionParser(usage=usage)

    parser.add_option(
        "-a",
        "--allocation-strategy",
        dest="strategy",
        type="choice",
        default="slow",
        choices=["blockwise", "frame-by-frame", "slow"],
        help="Algorithm used to allocate memory: `blockwise`, `slow` and `frame-by-frame`."
        "[default: %default]",
    )

    shortnames = ""
    for cls in ScannerBaseclass.scanner_classes:
        shortnames = shortnames + (("`%s`, ") % (cls.shortname()))
    parser.add_option(
        "-t",
        "--test-algorithms",
        dest="algorithms_str",
        action="store",
        default="linear-cext",
        help="Algorithms used to test memory: "
        + shortnames[0:-2]
        + " and `?` for more detailed information about algorithms. "
        "[default: %default]",
    )

    parser.add_option(
        "-f",
        "--report-frequency",
        dest="report_every",
        default=50,
        type=int,
        help="Report performance statistics every REPORT_EVERY frames. `0` disables this report."
        "[default: %default]",
    )

    parser.add_option(
        "-s",
        "--status_file",
        dest="status_file",
        default="/tmp/memtest_status",
        metavar="PATH",
        help="The path to the status file used by this program. The file will be created, if it does not exists. [default: %default]",
    )

    parser.add_option(
        "-r",
        "--run-time",
        dest="run_time",
        default=5 * 60,
        type=int,
        help="(slow scheduler only) Time for a single full test of all frames (no hotplug/shake)",
    )

    parser.add_option(
        "--frames-per-check",
        dest="frames_per_check",
        default=16384 // 4,
        type=int,
        help="(slow scheduler only) number of frames to check between sleeps",
    )

    parser.add_option(
        "-1",
        dest="run_pass1",
        action="store_true",
        default=False,
        help="run pass 1 (buddy-claimer)",
    )

    parser.add_option(
        "-4",
        dest="run_pass4",
        action="store_true",
        default=False,
        help="run pass 4 (custom claimers, see --enable-p4-claimers)",
    )

    parser.add_option(
        "--enable-p4-claimers",
        dest="pass4_claim_str",
        action="store",
        default="",
        help="select claimers to run in pass 4",
    )

    parser.add_option(
        "--no-delay",
        dest="no_delay",
        action="store_true",
        default=False,
        help="Do not sleep while idle",
    )

    parser.add_option(
        "--retest-time",
        dest="retest_time",
        default=24 * 60 * 60,
        type=int,
        help="time between repeated tests of a frame in seconds",
    )

    parser.add_option(
        "--logfile",
        dest="report_logfile",
        default=None,
        help="frame test statistics log file",
    )

    parser.add_option(
        "--loop-count",
        dest="loop_count",
        default=0,
        type=int,
        help="Number of outer loops to run. 0 means infinite (original behaviour). [default: %default]",
    )

    parser.add_option(
        "--loop-interval",
        dest="loop_interval",
        default=-1,
        type=int,
        help="Seconds to sleep between loops. "
        "-1 uses the original adaptive delay (based on progress), "
        "0 means no sleep, >0 means fixed sleep between loops. [default: %default]",
    )

    parser.add_option(
        "--reset-status",
        dest="reset_status",
        action="store_true",
        default=False,
        help="Reset all frame status in the status file before running tests.",
    )

    if serial_available:
        parser.add_option(
            "--serial",
            dest="serial_port",
            default=None,
            help="device for serial status output",
        )

    (options, args) = parser.parse_args()

    if len(args) != 0:
        parser.error("No arguments supported!")

    if options.report_every < 0:
        parser.error("report-frequency must be > 0")

    path = options.status_file

    all_passes = False
    if not options.run_pass1 and not options.run_pass4:
        all_passes = True
        options.run_pass1 = True

    if options.run_pass4 and options.pass4_claim_str == "":
        parser.error("No claimers selected for pass 4")

    pass4_claimers = 0
    if len(options.pass4_claim_str) > 0:
        for word in options.pass4_claim_str.split(","):
            if word in physmem.claimer_names:
                pass4_claimers = pass4_claimers | physmem.claimer_names[word]
            else:
                print("ERROR: Unknown claimer name >%s<" % word)
                print("Available claimers:")
                for claimer in physmem.claimer_names.keys():
                    print("  %s" % claimer)
                sys.exit(1)

    available_algos = dict(
        (cls.shortname(), cls) for cls in ScannerBaseclass.scanner_classes
    )

    if options.algorithms_str == "?":
        print("Available test algorithms:")
        maxlen = max(len(s) for s in available_algos)
        for alg in sorted(available_algos):
            print(f"   {alg:<{maxlen}}: {available_algos[alg].name()}")
        sys.exit(1)

    test_algos = []
    if len(options.algorithms_str) > 0:
        for word in options.algorithms_str.split(","):
            if word in available_algos:
                test_algos.append(word)
            elif word[-1] == "*":
                for alg in available_algos:
                    if word[0:-1] == alg[0 : len(word) - 1]:
                        test_algos.append(alg)
            else:
                print("ERROR: Unknown algorithm name >%s<" % word)
                sys.exit(2)

    test_algos = list(set(test_algos))

    reporter = PrintTestReporting()
    test_algos = [available_algos[a](reporter) for a in test_algos]

    timestamping = status.TimestampingFacility()

    pageflags = kpage.FlagsDataSource("flags", "/proc/kpageflags").open()
    pagecount = kpage.CountDataSource("count", "/proc/kpagecount").open()

    num_frames = pageflags.num_frames()
    frame_config_class = frame.FrameStatus

    cfg = status.FileBasedConfiguration(path, num_frames, frame_config_class)
    # 关键：只 open 一次，保持整个进程生命周期，不再在 with 中关闭 mmap
    cfg_ctx = cfg.open()
    config_view = cfg_ctx.__enter__()

    if options.reset_status:
        print("Resetting all frame status in %s" % path)
        reset_all_frames_in_config(config_view, num_frames)

    device_name = "/dev/phys_mem"
    physmem_dev = physmem.Physmem(device_name)

    if serial_available and options.serial_port is not None:
        print("Using serial port %s for status" % options.serial_port)
        serdev = serial.Serial(options.serial_port, 115200)
    else:
        serdev = None

    reporting = PrintSchedulerReporting(
        options.report_every, options.report_logfile, serdev
    )

    if "frame-by-frame" == options.strategy:
        scheduler_factory = scheduling.simple.SimpleSchedulerFactory(
            physmem_dev, test_algos, pageflags, pagecount, reporting, options.retest_time
        )
    elif "blockwise" == options.strategy:
        scheduler_factory = scheduling.blockwise.SimpleBlockwiseSchedulerFactory(
            physmem_dev,
            test_algos,
            pageflags,
            pagecount,
            timestamping,
            reporting,
            options.retest_time,
        )
    elif "slow" == options.strategy:
        scheduler_factory = scheduling.slow.SlowSchedulerFactory(
            physmem_dev,
            test_algos,
            pageflags,
            pagecount,
            timestamping,
            reporting,
            options.retest_time,
        )
    else:
        raise ValueError("Unknown strategy: %s" % options.strategy)

    print(
        "Using the '%s' with %d test algorithm%s"
        % (
            scheduler_factory.name(),
            len(test_algos),
            "" if len(test_algos) == 1 else "s",
        )
    )

    looptest = 0
    previously_tested = -1
    delay_factor = 1

    while True:
        if options.loop_count > 0 and looptest >= options.loop_count:
            print("Reached loop limit (%d), exiting main loop" % options.loop_count)
            break

        print("(loop %d)" % looptest)
        current_loop = looptest
        looptest += 1

        # loop 开头：打印一份“当前全局状态”的统计
        tested = print_stats(
            config_view, timestamping, pageflags, options.report_logfile, serdev
        )

        # loop 间隔控制
        if options.loop_interval == -1:
            if (not options.no_delay) and previously_tested == tested:
                print(
                    "Nothing happened, sleeping for %d second%s"
                    % (delay_factor, "s" if delay_factor != 1 else "")
                )
                time.sleep(delay_factor)
                delay_factor *= 2
                if delay_factor > 500:
                    delay_factor = 500
            else:
                delay_factor = 1
        else:
            if options.loop_interval > 0:
                print(
                    "Sleeping for %d second%s between loops"
                    % (
                        options.loop_interval,
                        "s" if options.loop_interval != 1 else "",
                    )
                )
                time.sleep(options.loop_interval)
            # ==0: no sleep

        previously_tested = tested

        scheduler = scheduler_factory.new_instance(config_view)

        if options.run_pass1:
            print("------ pass 1 (Buddy-Claimer) ------")
            starttime = time.time()
            while time.time() - starttime < options.run_time:
                reporting.reset()
                max_runtime = options.run_time - (time.time() - starttime)
                if (
                    hasattr(scheduler, "run")
                    and scheduler.__class__.__name__ == "SimpleScheduler"
                ):
                    scheduler.run(0, num_frames, physmem.SOURCE_FREE_BUDDY_PAGE)
                else:
                    scheduler.run(
                        0,
                        num_frames,
                        physmem.SOURCE_FREE_BUDDY_PAGE,
                        options.frames_per_check,
                        max_runtime,
                        options.run_time,
                    )
                reporting.print_stats()

        if options.run_pass4:
            print("------ pass 4 (%s) ------" % options.pass4_claim_str)
            starttime = time.time()
            while time.time() - starttime < options.run_time:
                reporting.reset()
                max_runtime = options.run_time - (time.time() - starttime)
                scheduler.run(
                    0,
                    num_frames,
                    pass4_claimers,
                    options.frames_per_check,
                    max_runtime,
                    options.run_time,
                )
                reporting.print_stats()
                if serdev:
                    print_stats(
                        config_view,
                        timestamping,
                        pageflags,
                        options.report_logfile,
                        serdev,
                    )

        # === 新增：本轮 loop 结束后的汇总统计 ===
        print("====== End of loop %d summary ======" % current_loop)
        print_stats(
            config_view, timestamping, pageflags, options.report_logfile, serdev
        )

    # 最终总统计
    print("====== Final summary after all loops ======")
    print_stats(config_view, timestamping, pageflags, options.report_logfile, serdev)

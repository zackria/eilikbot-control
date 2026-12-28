"""EilikBot Control: drive Eilik from the browser.

    eilik_ui.py            open the panel at http://127.0.0.1:8765
    eilik_ui.py --demo     same, with a pretend robot (nothing is sent over USB)

The robot is only contacted when you press something: polling it would keep it
in laptop mode. One action runs at a time; Stop ends everything.
"""
import argparse
import functools
import webbrowser
from http.server import ThreadingHTTPServer

from eilikbot.app.controller import Controller
from eilikbot.app.speaker import Speaker
from eilikbot.app.web import make_handler
from eilikbot.link import DemoLink, UsbLink
from eilikbot.robot import Robot
from eilikbot.live import Monitor


def build_controller(port=None, demo=False, speaker=None):
    """Wire the parts together; the only place that chooses real or pretend."""
    link = UsbLink
    if demo:  # one pretend robot whose pose survives reconnecting
        fake = DemoLink()
        link = functools.partial(DemoLink, pose=fake.pose, log=fake.log)
    return Controller(functools.partial(Robot, port, link=link, commanded={}), speaker or Speaker(),
                      Monitor(functools.partial(link, port)))


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--port", help="USB serial port of the robot")
    parser.add_argument("--web-port", type=int, default=8765)
    parser.add_argument("--demo", action="store_true", help="no robot needed")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    controller = build_controller(args.port, args.demo)
    server = ThreadingHTTPServer(("127.0.0.1", args.web_port), make_handler(controller, args.demo))
    url = "http://127.0.0.1:%d" % args.web_port
    print("EilikBot Control: %s   (Ctrl-C to quit)" % url)
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        controller.speaker.stop()
        controller.cancel()
        controller.unwatch()

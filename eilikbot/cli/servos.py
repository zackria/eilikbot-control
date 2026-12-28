"""Commands that move servos."""
import sys
import time

from eilikbot.control import ServoControl, servo_records
from eilikbot.device import current_positions, move_targets, set_targets
from eilikbot.errors import ProtocolError
from eilikbot.joints import SERVO_LIMITS as LIMITS
from eilikbot.transport import open_port


def cmd_move(args):
    if not args.yes:
        sys.exit("refusing to move servos without --yes (this command is untested on hardware)")
    targets = []
    for item in args.targets:
        sid, pos = (int(x, 0) for x in item.split("="))
        if not 1 <= sid <= 4:
            sys.exit("servo id must be 1-4")
        lo, hi = LIMITS[sid]
        if not lo <= pos <= hi:
            sys.exit("servo %d position must be %d-%d (1500 is neutral)" % (sid, lo, hi))
        if sid in dict(targets):
            raise ValueError("duplicate servo id %d" % sid)
        targets.append((sid, pos))
    with open_port(args.port) as port:
        actual = move_targets(port, dict(targets), args.backend)
    print("target reached: %s" % actual)


def cmd_nudge(args):
    """Move one servo by a small delta from where it is now, optionally return."""
    if abs(args.delta) > 60:
        sys.exit("nudge is limited to +/-60 units")
    with open_port(args.port) as port:
        if args.backend == "control":
            control = ServoControl(port).connect()
            positions, move = control.positions, control.move
        else:
            positions = lambda: current_positions(port)
            move = lambda targets: set_targets(port, targets)
        start = positions()[args.id]
        if start == 0:
            raise ProtocolError("zero servo feedback; power-cycle Eilik before movement")
        lo, hi = LIMITS[args.id]
        target = start + args.delta
        if not lo <= start <= hi or not lo <= target <= hi:
            sys.exit("servo %d is at %d; start and target %d must both be within %d-%d"
                     % (args.id, start, target, lo, hi))
        print("servo %d: %d -> %d" % (args.id, start, target), flush=True)
        failure = None
        try:
            move({args.id: target})
            print("now reads %d" % positions()[args.id])
        except (ProtocolError, OSError) as err:
            failure = err
            raise
        finally:
            if args.back:
                try:
                    move({args.id: start})
                    print("returned, reads %d" % positions()[args.id])
                except (ProtocolError, OSError) as restore_error:
                    if failure is None:
                        raise
                    print("restore also failed: %s" % restore_error, file=sys.stderr)


def cmd_hold(args):
    """Keep one servo at a position by re-sending it, until Ctrl-C or --seconds.

    The firmware drops the control session after ~3 s of silence and then its own
    routine drives the servo again, so this only holds while it is running.
    """
    lo, hi = LIMITS[args.id]
    if not lo <= args.pos <= hi:
        sys.exit("servo %d position must be %d-%d" % (args.id, lo, hi))
    record = servo_records({args.id: args.pos})
    end = time.monotonic() + args.seconds if args.seconds else None
    with open_port(args.port) as port:
        control = ServoControl(port).connect()
        print("holding servo %d at %d (Ctrl-C to stop)" % (args.id, args.pos), flush=True)
        try:
            while end is None or time.monotonic() < end:
                control.request(2, 2, record)
                time.sleep(0.25)
        except KeyboardInterrupt:
            pass
        print("stopped; servo %d reads %d" % (args.id, control.positions()[args.id]))


def register(sub):
    n = sub.add_parser("nudge")
    n.add_argument("id", type=int, choices=[1, 2, 3, 4])
    n.add_argument("delta", type=int)
    n.add_argument("--back", action="store_true")
    n.add_argument("--backend", choices=["direct", "control"], default="direct",
                   help="direct: 0xA2; control: experimental 0x60 with enable")
    n.set_defaults(fn=cmd_nudge)
    ho = sub.add_parser("hold", help="keep one servo still while running (control backend)")
    ho.add_argument("id", type=int, choices=[1, 2, 3, 4], nargs="?", default=1)
    ho.add_argument("pos", type=int, nargs="?", default=1500)
    ho.add_argument("--seconds", type=float, default=0, help="stop after N seconds (default: until Ctrl-C)")
    ho.set_defaults(fn=cmd_hold)
    m = sub.add_parser("move")
    m.add_argument("targets", nargs="+", metavar="ID=POS")
    m.add_argument("--yes", action="store_true")
    m.add_argument("--backend", choices=["direct", "control"], default="direct",
                   help="direct: 0xA2; control: experimental 0x60 with enable")
    m.set_defaults(fn=cmd_move)

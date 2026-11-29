from datetime import datetime
from pathlib import Path

from core.database import get_all_weeks, get_photos_by_week
from core.files import file_hash, managed_path, unique_path, verified_copy

_unique_dest = unique_path
SCHEMES = {
    "week": "{iso_year}/W{week:02d}",
    "month": "{year}/{month:02d}",
    "day": "{year}/{month:02d}/{day:02d}",
}


def plan_organization(root, conn, scheme="week", cancelled=lambda: False):
    root = Path(root).resolve()
    template = SCHEMES.get(scheme, scheme)
    plan = []
    reserved = set()
    for year, week in get_all_weeks(conn):
        for photo in get_photos_by_week(conn, year, week):
            if cancelled():
                raise InterruptedError("Anulowano")
            src = Path(photo["path"])
            if not src.exists():
                continue
            src = managed_path(root, src) if root in src.resolve().parents else src.resolve()
            dt = datetime.fromisoformat(photo["date_taken"])
            folder = template.format(year=dt.year, month=dt.month, day=dt.day, iso_year=year, week=week)
            dst = managed_path(root, root / folder / src.name)
            if src == dst:
                continue
            # Also recognize copies made by a previous run after a name collision.
            candidates = [dst] + list(dst.parent.glob(dst.stem + "_*" + dst.suffix))
            if any(
                p.is_file()
                and p.stat().st_size == src.stat().st_size
                and file_hash(p, cancelled) == file_hash(src, cancelled)
                for p in candidates
            ):
                continue
            base = dst
            counter = 1
            while dst.exists() or str(dst) in reserved:
                dst = base.with_name(f"{base.stem}_{counter}{base.suffix}")
                counter += 1
            reserved.add(str(dst))
            plan.append((str(src), str(dst)))
    return plan


def organize_photos(
    root, db_conn, mode="copy", scheme="week", cancelled=lambda: False, callback=None, plan=None
):
    if mode not in ("copy", "move"):
        raise ValueError("mode")
    plan = plan if plan is not None else plan_organization(root, db_conn, scheme, cancelled)
    completed = []
    for index, (source, target) in enumerate(plan):
        if cancelled():
            raise InterruptedError("Anulowano")
        src = Path(source)
        dst = managed_path(root, target)
        verified_copy(src, dst, cancelled)
        if mode == "move":
            # Persist each path change; roll back this file if DB update fails.
            try:
                db_conn.execute(
                    "UPDATE photos SET path=?,filename=? WHERE path=?", (str(dst), dst.name, str(src))
                )
                db_conn.commit()
            except Exception:
                dst.unlink()
                raise
            try:
                src.unlink()
            except Exception:
                db_conn.execute(
                    "UPDATE photos SET path=?,filename=? WHERE path=?", (str(src), src.name, str(dst))
                )
                db_conn.commit()
                dst.unlink()
                raise
        completed.append((str(src), str(dst)))
        if callback:
            callback(index + 1, len(plan), dst.name)
    return completed

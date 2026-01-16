from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from dotenv import load_dotenv

from shuttle_planner.io import load_problem
from shuttle_planner.planner import plan_routes


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="送迎方法自動生成ツール")
    parser.add_argument("--input", required=True, help="入力JSONファイル")
    parser.add_argument("--depart", required=False, help="出発時刻 HH:MM（入力JSONの depart_time を上書き）")
    parser.add_argument(
        "--no-google",
        action="store_true",
        help="Google API を呼ばず、入力に lat/lng と time_matrix（分）を要求します",
    )
    parser.add_argument("--cache-db", required=False, help="キャッシュDBパス（既定: .cache/shuttle_cache.sqlite3）")
    parser.add_argument("--cache-ttl-days", type=int, required=False, help="キャッシュTTL（日）")

    args = parser.parse_args()

    api_key = os.getenv("GOOGLE_MAPS_API_KEY")

    problem = load_problem(Path(args.input), depart_override=args.depart)

    result = plan_routes(
        problem,
        use_google=(not args.no_google),
        google_api_key=api_key,
        cache_db_path=args.cache_db,
        cache_ttl_days=args.cache_ttl_days,
    )

    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

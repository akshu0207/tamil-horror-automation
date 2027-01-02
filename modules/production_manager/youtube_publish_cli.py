"""Explicitly upload one reviewed video after its matching ledger approval."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from modules.production_manager.store import ProductionStore
from modules.production_manager.youtube_api import build_upload_service, upload_approved_video
from modules.production_manager.policy_gate import validate_upload_policy


def main() -> int:
    parser=argparse.ArgumentParser(description="Upload one human-approved YouTube MP4.")
    parser.add_argument("--content-key",required=True,help="Exact target_key on an approved youtube_upload request")
    parser.add_argument("--video",required=True)
    parser.add_argument("--metadata",required=True,help="JSON with reviewed title, description and optional tags")
    parser.add_argument("--publish-at",help="Future ISO-8601 timestamp with timezone; scheduled video remains private")
    parser.add_argument("--client-secrets",default="secrets/youtube-client-secret.json")
    parser.add_argument("--token-file",default="data/youtube-upload-token.json")
    parser.add_argument("--database",default="data/production.db")
    args=parser.parse_args()
    store=ProductionStore(args.database)
    status=store.approval_status("youtube_upload",args.content_key)
    if status!="approved":
        parser.error(f"Upload blocked: approval for youtube_upload:{args.content_key} is {status or 'missing'}.")
    metadata_path=Path(args.metadata)
    if not metadata_path.is_file():
        parser.error(f"Metadata file not found: {metadata_path}")
    metadata=json.loads(metadata_path.read_text(encoding="utf-8"))
    if not isinstance(metadata,dict):
        parser.error("Metadata JSON must be an object.")
    try:
        policy_result=validate_upload_policy(metadata)
    except ValueError as exc:
        parser.error(str(exc))
    made_for_kids=policy_result["made_for_kids"]
    youtube=build_upload_service(args.client_secrets,args.token_file)
    if store.approval_status("youtube_upload",args.content_key)!="approved":
        parser.error("Upload blocked: approval changed while OAuth was being prepared.")
    result=upload_approved_video(
        youtube,args.video,title=str(metadata.get("title","")),
        description=str(metadata.get("description","")), made_for_kids=made_for_kids,
        contains_synthetic_media=policy_result["ai_disclosure"] == "required",
        tags=metadata.get("tags",[]),publish_at=args.publish_at,
    )
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0

if __name__=="__main__":
    raise SystemExit(main())

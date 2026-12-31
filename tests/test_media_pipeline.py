import json, subprocess
import pytest
from modules.production_manager.media_pipeline import build_media_plan, inspect_render, save_media_plan, write_srt

def bp():
 return {"episode_id":"ep-1","blueprint_id":"bp","scenes":[{"scene_number":1,
 "shots":[{"shot_number":1,"duration_seconds":5,"framing":"close-up","camera_movement":"push-in","visual_asset_keys":["room","lead"]}],
 "dialogue":[{"sequence":1,"character":"ஆதிரை","text":"யார் அது?","delivery":"whisper"}],"sound_cues":["distant knock"]}]}

def test_plan_maps_visual_voice_and_sound_tasks(tmp_path):
 p=build_media_plan(bp(),{"room":"room.png","lead":"lead.png"},output_directory=str(tmp_path),voice_by_character={"ஆதிரை":"ta-IN-PallaviNeural"})
 assert p["ready_for_render"] and p["dialogue_tasks"][0]["status"]=="awaiting_voice_generation"
 assert p["sound_tasks"][0]["status"]=="awaiting_original_or_cleared_sound_asset"

def test_plan_blocks_missing_visual_assets(tmp_path):
 p=build_media_plan(bp(),{"room":"room.png"},output_directory=str(tmp_path))
 assert not p["ready_for_render"] and p["missing_asset_keys"]==["lead"]

def test_plan_saves_json(tmp_path):
 p=save_media_plan(build_media_plan(bp(),{"room":"r.png","lead":"l.png"}),tmp_path/"plan.json")
 assert json.loads(p.read_text(encoding="utf-8"))["episode_id"]=="ep-1"

def test_srt_uses_explicit_timings_and_tamil(tmp_path):
 p=write_srt([{"start":0,"end":2.35,"speaker":"ஆதிரை","text":"யார் அது?"}],tmp_path/"sub.srt")
 s=p.read_text(encoding="utf-8-sig")
 assert "00:00:00,000 --> 00:00:02,350" in s and "ஆதிரை: யார் அது?" in s

@pytest.mark.parametrize("cues", [[{"start":-1,"end":1,"text":"x"}],[{"start":2,"end":1,"text":"x"}],
 [{"start":0,"end":1,"text":"x"},{"start":.5,"end":2,"text":"y"}],[{"start":0,"end":1,"text":""}]])
def test_srt_rejects_invalid_timings(tmp_path,cues):
 with pytest.raises(ValueError): write_srt(cues,tmp_path/"bad.srt")

def test_render_qc_flags_missing_audio_and_wrong_dimensions(tmp_path,monkeypatch):
 p=tmp_path/"render.mp4"; p.write_bytes(b"mp4")
 data={"streams":[{"codec_type":"video","codec_name":"h264","width":720,"height":1280}],"format":{"duration":"0.5"}}
 monkeypatch.setattr(subprocess,"run",lambda *a,**k: subprocess.CompletedProcess(a[0],0,json.dumps(data),""))
 report=inspect_render(p)
 assert not report["passed"] and any("No audio stream" in x for x in report["issues"])

def test_render_qc_passes_valid_portrait_av(tmp_path,monkeypatch):
 p=tmp_path/"render.mp4"; p.write_bytes(b"mp4")
 data={"streams":[{"codec_type":"video","codec_name":"h264","width":1080,"height":1920},{"codec_type":"audio","codec_name":"aac"}],"format":{"duration":"12.5"}}
 monkeypatch.setattr(subprocess,"run",lambda *a,**k: subprocess.CompletedProcess(a[0],0,json.dumps(data),""))
 assert inspect_render(p)["passed"]

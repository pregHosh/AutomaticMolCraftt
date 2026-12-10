"""Verify run-configuration provenance columns attached by /generated/load.

    python test_generated_provenance.py
"""
from __future__ import annotations

import pathlib
import sys
import tempfile

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import main as b  # noqa: E402


def _write_run(
    root: pathlib.Path,
    model: str,
    date: str,
    token: str,
    n_mols: int,
    config: dict | None,
    config_in_parent: bool = False,
) -> pathlib.Path:
    run_dir = root / model / date / token
    out_dir = run_dir / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    for i in range(n_mols):
        (out_dir / f"mol_{i:03d}.xyz").write_text(
            "2\n\nH 0 0 0\nH 0 0 0.74\n",
            encoding="utf-8",
        )
    if config is not None:
        cfg_path = (run_dir if config_in_parent else out_dir) / "config.yaml"
        cfg_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return out_dir


def test_cfg_run_provenance() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        _write_run(
            root,
            model="edm_formed_concat_mad",
            date="2026-06-04",
            token="cfg3",
            n_mols=3,
            config={
                "diffusion_steps": 900,
                "interference": {
                    "task_type": "cfg",
                    "sampling_mode": "sample",
                    "num_generate": 100,
                    "batch_size": 25,
                    "n_frames": 1,
                    "max_mol_size": 60,
                    "seed": 42,
                    "property_names": ["gap"],
                    "target_values": [5.0],
                    "condition_configs": {
                        "cfg_scale": 3.0,
                        "cfg_scale_schedule": "cosine",
                    },
                },
            },
        )
        res = b.generated_load(
            b.GeneratedLoadRequest(
                model="edm_formed_concat_mad",
                date="2026-06-04",
                token="cfg3",
                prefix="gen",
                root=str(root),
            )
        )
        assert len(res["ids"]) == 3
        cols = res["columns"]
        assert cols["gen_model"] == ["edm_formed_concat_mad"] * 3
        assert cols["gen_run"] == ["2026-06-04/cfg3"] * 3
        assert cols["gen_task_type"] == ["cfg"] * 3
        assert cols["gen_sampling_mode"] == ["sample"] * 3
        assert cols["gen_seed"] == [42] * 3
        assert cols["gen_steps"] == [900] * 3
        assert cols["gen_cfg_scale"] == [3.0] * 3
        assert cols["gen_cfg_schedule"] == ["cosine"] * 3
        assert cols["gen_target"] == ["gap=5"] * 3
        assert "gen_denoising_strength" not in cols
        assert "gen_reference" not in cols
        assert set(res["meta"]["numericColumns"]) == {"gen_seed", "gen_steps", "gen_cfg_scale"}
        assert set(res["meta"]["categoricalColumns"]) == {
            "gen_model",
            "gen_run",
            "gen_task_type",
            "gen_sampling_mode",
            "gen_cfg_schedule",
            "gen_target",
        }
        assert res["columnOrder"] == list(cols.keys())


def test_inpaint_and_zero_values_preserved() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        _write_run(
            root,
            model="edm_nhc_op",
            date="2026-06-05",
            token="d045",
            n_mols=2,
            config_in_parent=True,
            config={
                "diffusion_steps": 900,
                "seed": 0,
                "interference": {
                    "task_type": "inpaint_cfg",
                    "sampling_mode": "sample_hybrid",
                    "property_names": ["gap", "dipole"],
                    "target_values": [5.0, 2.5],
                    "condition_configs": {
                        "cfg_scale": 0.0,
                        "reference_structure_path": "/private/local/dir/00008153_LB-C.xyz",
                        "inpaint_cfgs": {
                            "denoising_strength": 0.45,
                            "constraint_strength": 0.8,
                        },
                    },
                },
            },
        )
        res = b.generated_load(
            b.GeneratedLoadRequest(
                model="edm_nhc_op",
                date="2026-06-05",
                token="d045",
                root=str(root),
            )
        )
        cols = res["columns"]
        assert cols["gen_seed"] == [0, 0]
        assert cols["gen_cfg_scale"] == [0.0, 0.0]
        assert cols["gen_denoising_strength"] == [0.45, 0.45]
        assert cols["gen_target"] == ["gap=5, dipole=2.5"] * 2
        assert cols["gen_reference"] == ["00008153_LB-C.xyz"] * 2
        assert "/private/" not in cols["gen_reference"][0]


def test_missing_config_still_attaches_model_and_run() -> None:
    with tempfile.TemporaryDirectory() as td:
        root = pathlib.Path(td)
        _write_run(
            root,
            model="legacy_model",
            date="2026-05-01",
            token="run1",
            n_mols=2,
            config=None,
        )
        res = b.generated_load(
            b.GeneratedLoadRequest(
                model="legacy_model",
                date="2026-05-01",
                token="run1",
                root=str(root),
            )
        )
        assert res["columns"] == {
            "gen_model": ["legacy_model", "legacy_model"],
            "gen_run": ["2026-05-01/run1", "2026-05-01/run1"],
        }
        assert res["meta"]["numericColumns"] == []
        assert res["meta"]["categoricalColumns"] == ["gen_model", "gen_run"]


def main() -> int:
    test_cfg_run_provenance()
    test_inpaint_and_zero_values_preserved()
    test_missing_config_still_attaches_model_and_run()
    print("OK: generated provenance columns")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

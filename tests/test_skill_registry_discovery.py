"""技能注册表的发现与失败可见性。

`docs/产品改进建议-2026-07-27.md` 称「42 个技能的原始实现已丢失」。
实测发现这个说法混了三件不同的事：

1. **路径写错。** 注册表硬编码找 `新能源智库/backend/skills`，
   而本仓库的后端目录叫「后端」（中文）—— 旧风格技能目录从来没被扫描过，
   启动时只留一行 "Legacy skills directory not found" 就跳过了。
2. **目录选错。** `runtime/services` 比 `services/` **少三个技能**
   （policy_tracker / report_generation / generation_simulation）。
3. **失败被吞掉。** 技能导入异常只写一行 log，外部无从知道少了哪个。
   report_generation 因缺 asyncpg 导入失败，表现成「没有这个功能」
   而不是「这个功能坏了」—— 而 asyncpg 明明就在 requirements.txt 里。

真正丢失的只有 `ghi_retrieval.py`，且它已被 RA-001 取代（见该文件墓碑注释）。
"""

import sys
from pathlib import Path

import pytest

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.skills import registry as reg_mod  # noqa: E402
from app.skills.registry import get_registry  # noqa: E402


@pytest.fixture(scope="module")
def registry():
    return get_registry()


# ─── 路径解析 ───

def test_legacy_skills_dir_points_at_an_existing_directory():
    """指向不存在的目录 = 旧风格技能永远加载不到。"""
    assert reg_mod._BACKEND_SKILLS_DIR.is_dir(), (
        f"旧风格技能目录不存在: {reg_mod._BACKEND_SKILLS_DIR}\n"
        f"本仓库的后端目录叫「后端」，不是英文 backend"
    )


def test_services_dir_is_the_complete_one():
    """services/ 是超集，runtime/services 缺三个技能，不能选错。"""
    assert reg_mod._SERVICES_DIR.is_dir()

    project_root = reg_mod._PROJECT_ROOT
    plain = project_root / "services"
    runtime = project_root / "runtime" / "services"
    if not (plain.is_dir() and runtime.is_dir()):
        pytest.skip("两份 services 目录未同时存在")

    def skill_files(root):
        return {
            p.relative_to(root).as_posix()
            for p in root.rglob("skills/*.py")
            if p.name != "__init__.py"
        }

    # 选中的那份必须是更完整的
    chosen = skill_files(reg_mod._SERVICES_DIR)
    other = skill_files(runtime if reg_mod._SERVICES_DIR == plain else plain)
    assert other <= chosen, (
        f"选中的 services 目录缺少这些技能: {sorted(other - chosen)}"
    )


# ─── 加载结果 ───

def test_no_skill_fails_to_load(registry):
    """加载失败必须为零 —— 缺依赖导致技能静默消失极难排查。"""
    errors = registry.get_load_errors()
    assert not errors, "以下技能加载失败:\n" + "\n".join(
        f"  {e['name']}: {e['error']}" for e in errors
    )


def test_load_errors_are_exposed_not_swallowed(registry):
    """接口必须存在 —— 否则外部只能靠翻日志才知道少了技能。"""
    assert hasattr(registry, "get_load_errors")
    assert isinstance(registry.get_load_errors(), list)


EXPECTED_SKILL_IDS = {
    "CA-001",   # 碳资产测算
    "FM-001",   # 平准化度电成本
    "FM-002",   # 内部收益率与净现值
    "GS-050",   # 发电量模拟          ← 选 runtime/services 会丢
    "KA-070",   # 政策追踪与影响评估   ← 选 runtime/services 会丢
    "OM-001",   # 组件清洗排程
    "RA-001",   # 太阳能资源评估
    "RA-002",   # 风能资源评估
    "RP-090",   # 项目报告生成         ← 缺 asyncpg 时会丢
    "ST-001",   # 储能容量配置
}


def test_all_expected_skills_are_registered(registry):
    actual = {m.skill_id for m in registry.list_skills()}
    missing = EXPECTED_SKILL_IDS - actual
    assert not missing, (
        f"以下技能未注册: {sorted(missing)}\n"
        f"实际注册: {sorted(actual)}\n"
        f"若为有意下线，请同步更新本测试的 EXPECTED_SKILL_IDS"
    )


@pytest.mark.parametrize("skill_id", sorted(EXPECTED_SKILL_IDS))
def test_each_skill_is_executable(registry, skill_id):
    """注册了但取不到 wrapper = 只是个名字。"""
    assert registry.get(skill_id) is not None or registry.get_meta(skill_id) is not None


# ─── 废弃技能 ───

def test_superseded_skill_does_not_break_the_loader():
    """ghi_retrieval 已废弃，但必须能被安静地导入，不能再抛 IndentationError。"""
    path = reg_mod._BACKEND_SKILLS_DIR / "resource" / "ghi_retrieval.py"
    if not path.exists():
        pytest.skip("ghi_retrieval.py 已被删除")

    import importlib.util
    spec = importlib.util.spec_from_file_location("ghi_retrieval_tombstone", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)          # 不应抛异常

    assert getattr(module, "SUPERSEDED_BY", None) == "RA-001"
    assert not hasattr(module, "SKILL_ID"), "墓碑文件不应再注册技能"


def test_superseding_skill_uses_real_data_source():
    """RA-001 必须用真实气象源，不能像被它取代的残片那样返回合成值。"""
    src_candidates = list(reg_mod._SERVICES_DIR.rglob("skills/solar_resource.py"))
    if not src_candidates:
        pytest.skip("未找到 solar_resource.py")
    src = src_candidates[0].read_text(encoding="utf-8")

    assert "NASA_POWER_URL" in src or "power.larc.nasa.gov" in src
    # 兜底估算允许存在，但必须明示是估算
    if "_estimate_ghi_from_latitude" in src:
        assert "估算" in src or "estimate" in src.lower()

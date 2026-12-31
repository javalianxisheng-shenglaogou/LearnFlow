"""轻量级表结构补丁：为已存在的数据库补齐新增列。

``Base.metadata.create_all`` 只会创建缺失的表，不会修改已有表；开发阶段没有引入
Alembic 迁移脚本，因此新增列通过本模块在应用启动时幂等补齐（SQLite / PostgreSQL 通用）。
"""
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

# (表名, 列名, 列定义 DDL)
_COLUMN_PATCHES: tuple[tuple[str, str, str], ...] = (
    ("user_profiles", "avatar", "VARCHAR(20) NOT NULL DEFAULT ''"),
    ("messages", "suggestions", "JSON NOT NULL DEFAULT '[]'"),
)


def ensure_schema_updates(engine: Engine) -> list[str]:
    """检查并补齐 ``_COLUMN_PATCHES`` 中缺失的列，返回本次实际执行的补丁列表。"""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    applied: list[str] = []
    for table, column, ddl in _COLUMN_PATCHES:
        if table not in existing_tables:
            continue
        columns = {item["name"] for item in inspector.get_columns(table)}
        if column in columns:
            continue
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}"))
        applied.append(f"{table}.{column}")
    return applied

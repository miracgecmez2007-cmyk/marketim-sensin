"""Sentinel-1 ön işleme (rtc / grd) ve kullanımda alanları

Sürüm: 0002
Önceki: 0001
Tarih: 2026-12-05

Neden: arazi düzeltmeli radar (RTC) ~2 hafta gecikiyor; aradaki günler ham radardan (GRD) GEÇİCİ olarak doldurulur.
- on_isleme: Sentinel-1 ölçümünün kaynağı ("rtc" kesin, "grd" geçici); Sentinel-2'de boş.
- kullanimda: aynı çekimin RTC ölçümü gelince geçici GRD ölçümü False olur (kayıt silinmez).
Var olan bütün Sentinel-1 ölçümleri RTC'dir; geçişte "rtc" olarak işaretlenir. Hiçbir kayıt silinmez.
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('uydu_olcumleri', schema=None) as batch_op:
        batch_op.add_column(sa.Column('on_isleme', sa.String(length=4), nullable=True))
        batch_op.add_column(sa.Column('kullanimda', sa.Boolean(), server_default=sa.true(), nullable=False))
        batch_op.create_check_constraint('ck_uydu_on_isleme', "on_isleme IS NULL OR on_isleme IN ('rtc', 'grd')")
    op.execute("UPDATE uydu_olcumleri SET on_isleme = 'rtc' WHERE kaynak = 'sentinel-1'")


def downgrade() -> None:
    with op.batch_alter_table('uydu_olcumleri', schema=None) as batch_op:
        batch_op.drop_constraint('ck_uydu_on_isleme', type_='check')
        batch_op.drop_column('kullanimda')
        batch_op.drop_column('on_isleme')

from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()


class GPU(db.Model):
    __tablename__ = "gpus"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False, unique=True)
    brand = db.Column(db.String(50))          # NVIDIA / AMD / Intel
    architecture = db.Column(db.String(100))  # e.g. Ada Lovelace, RDNA3
    release_year = db.Column(db.Integer)

    # Specs
    vram_gb = db.Column(db.Float)
    vram_type = db.Column(db.String(20))      # GDDR6X, HBM3 …
    vram_bus_width = db.Column(db.Integer)    # bits
    cuda_cores = db.Column(db.Integer)        # NVIDIA shader processors
    stream_processors = db.Column(db.Integer) # AMD
    base_clock_mhz = db.Column(db.Integer)
    boost_clock_mhz = db.Column(db.Integer)
    tdp_watt = db.Column(db.Integer)
    transistors_billion = db.Column(db.Float)
    die_size_mm2 = db.Column(db.Integer)
    process_node = db.Column(db.String(20))   # e.g. 4nm TSMC

    # Bandwidth / compute
    memory_bandwidth_gbps = db.Column(db.Float)
    fp32_tflops = db.Column(db.Float)

    # Benchmark scores (optional)
    passmark_score = db.Column(db.Integer)
    time_spy_score = db.Column(db.Integer)    # 3DMark Time Spy
    userbenchmark_score = db.Column(db.Float)

    # Meta
    source_url = db.Column(db.Text)
    crawled_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}

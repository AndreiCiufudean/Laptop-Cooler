"""Load the cooler parts in millimetres (the STL files are exported in metres)."""
import trimesh
from params import STL_DIR

BASES = ["Rear Left Base", "Rear Right Base", "Front Left Base", "Front Right Base"]
COVERS = ["Rear Left Cover", "Rear Right Cover", "Rear Fan Left Cover",
          "Rear Fan Right Cover", "Front Left Cover", "Front Right Cover"]


def load(name):
    """Return one part as a trimesh in assembled position, in mm."""
    mesh = trimesh.load(STL_DIR / f"Part Studio 1 - {name}.stl")
    mesh.apply_scale(1000.0)
    return mesh


def load_all():
    return {name: load(name) for name in BASES + COVERS}


if __name__ == "__main__":
    for name, mesh in load_all().items():
        print(f"{name:22s} watertight={mesh.is_watertight} "
              f"bounds={mesh.bounds.round(1).tolist()} volume={mesh.volume/1000:.1f} cm3")

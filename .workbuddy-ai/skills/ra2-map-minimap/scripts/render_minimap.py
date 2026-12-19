"""Run the shared renderer from the original project Skill command."""
from pathlib import Path
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
    from ra2map.render_minimap import main
    main()

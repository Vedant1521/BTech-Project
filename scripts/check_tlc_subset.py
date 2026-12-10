"""Cross-check the three-action R/D/P projection with the pinned, single-worker TLC."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.workflows import RoutingWorkflow

JAR_SHA1 = "bee4a54f3ee3d4afc347c3240ec2d9e93b075104"

SPEC = r"""---- MODULE Routing ----
EXTENDS TLC
CONSTANT Guard
VARIABLES eligible, read, saved, published, stale
Init == /\ eligible = TRUE /\ read = FALSE /\ saved = FALSE
        /\ published = FALSE /\ stale = FALSE
Read == /\ ~read /\ read' = TRUE /\ saved' = eligible
        /\ UNCHANGED <<eligible,published,stale>>
Drain == /\ eligible /\ eligible' = FALSE /\ UNCHANGED <<read,saved,published,stale>>
Publish == /\ read /\ ~published /\ published' = TRUE
           /\ stale' = (saved /\ ~eligible /\ ~Guard)
           /\ UNCHANGED <<eligible,read,saved>>
Next == Read \/ Drain \/ Publish
Safe == ~stale
====
"""


def run(jar):
    if hashlib.sha1(jar.read_bytes()).hexdigest() != JAR_SHA1:
        raise ValueError("TLC 1.7.4 release checksum mismatch")
    for mode, guard in (("unchecked",False), ("atomic_guard",True)):
        reference = enumerate_workflow(RoutingWorkflow(mode),depth_limit=3)
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            (folder/"Routing.tla").write_text(SPEC,encoding="ascii")
            (folder/"Routing.cfg").write_text("INIT Init\nNEXT Next\nINVARIANT Safe\nCONSTANT Guard = "
                                              +str(guard).upper()+"\n",encoding="ascii")
            proc = subprocess.run(["java","-Xmx256m","-jar",str(jar.resolve()),"-workers","1",
                                   "-deadlock","Routing"],cwd=folder,stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT,text=True,timeout=60)
        failed = "Invariant Safe is violated" in proc.stdout
        if failed != bool(reference.signatures) or (not failed and
                ("No error has been found" not in proc.stdout or proc.returncode != 0)):
            raise RuntimeError(proc.stdout)
        print(mode, "TLC stale reachable",failed,"Python signatures",len(reference.signatures),
              "TLC exit",proc.returncode,flush=True)


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jar",type=Path)
    run(parser.parse_args().jar)

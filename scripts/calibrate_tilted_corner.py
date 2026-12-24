"""Estimate camera from gravity and depth cues. Test the transverse wall separately.
Use on a down-tilted photo with a finite vertical and depth vanishing point.
Coordinates are absolute photo pixels, x right and y down. Each segment is [x0,y0,x1,y1].
The first wall follows depth. The other wall extends to its right at the left rear
corner or to its left at the right rear corner. No orthogonality of those walls is required.
"""
import argparse
import json
from pathlib import Path
import numpy as np


def unit(v):
    n = np.linalg.norm(v)
    if not np.isfinite(n) or n < 1e-9:
        raise ValueError("Unstable direction")
    return v / n


def vanishing(lines):
    l = np.asarray(lines, float).reshape(-1,2,2)
    m = l.mean(1)
    d = l[:,1]-l[:,0]
    n = d[:,::-1]*[1,-1]
    length = np.linalg.norm(d,axis=1)
    if len(l)<2 or min(length)<1 or np.linalg.cond(n/length[:,None])>100:
        raise ValueError("Use multiple separated lines with a finite vanishing point")
    target = np.sum(n*m,axis=1)
    w = 1/length
    for _ in range(30):
        p = np.linalg.lstsq(n*w[:,None],target*w,rcond=None)[0]
        dist = np.maximum(1e-6,np.linalg.norm(m-p,axis=1))
        residual = (n@p-target)/(2*dist)
        w = (1+residual**2)**(-.25)/dist
    return p


def calibrate(data):
    center = np.asarray(data.get("principal_px",np.array(data["size_px"])/2),float)
    v = vanishing(data["vertical_px"])
    y = vanishing(data["depth_px"])
    f2 = -(v-center)@(y-center)
    if not np.isfinite(f2) or f2<=0 or v[1]<=center[1]:
        raise ValueError("Verify pitch, image center and line families")
    f = np.sqrt(f2)
    K = np.array([[f,0,center[0]],[0,f,center[1]],[0,0,1]])
    def ray(p):
        return np.linalg.solve(K,np.r_[p,1.])
    up, depth = -unit(ray(v)),unit(ray(y))
    right = unit(np.cross(depth,up))
    axes = np.array([right,depth,up])
    side = data["side"]
    if side not in ("left","right"):
        raise ValueError("Expected left or right")
    s = 1 if side=="left" else -1
    normals, lengths = [], []
    for seg in data["transverse_px"]:
        a,b=np.asarray(seg,float).reshape(2,2)
        # The image line defines a plane of rays. Intersect it with the horizontal plane.
        t = axes @ unit(np.cross(np.cross(ray(a),ray(b)),up))
        if t[0]<0:
            t = -t
        normals.append([t[1],-t[0],0])
        lengths.append(np.linalg.norm(b-a))
    rear = unit(np.average(normals,axis=0,weights=lengths))
    angle = np.degrees(np.arccos(np.clip(-rear[0]*s,-1,1)))
    return dict(focal_px=float(f),K_native_px=K.tolist(),camera_to_room_cv=axes.tolist(),
                clockwise_roll_correction_deg=float(np.degrees(np.arctan2(*((v-center).tolist())))),
                down_pitch_deg=float(np.degrees(np.arcsin(-up[2]))),
                vertical_vp_px=v.tolist(),depth_vp_px=y.tolist(),
                side_normal=[s,0,0],rear_normal=rear.tolist(),
                interior_angle_deg=float(angle),deviation_deg=float(abs(angle-90)))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence",type=Path)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if args.output.resolve()==args.evidence.resolve():
        parser.error("Use distinct input and output")
    out=calibrate(json.loads(args.evidence.read_text(encoding="utf-8-sig")))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(out,indent=2),encoding="utf8")

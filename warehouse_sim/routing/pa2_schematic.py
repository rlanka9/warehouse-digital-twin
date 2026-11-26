import math, re

class PA2SchematicRouter:
    """Calibrated-schematic PA2 walkable router for the Python DES.

    Coordinates are the same warehouse-space coordinates rendered by Unified Studio.
    One coordinate unit is treated as one foot for synthetic physics. Every route is
    constrained to open corridors, explicit aisle connectors, and the target aisle.
    """
    Z={"E":(35,30,300,235,9),"W":(365,30,330,235,13),"P":(35,325,300,260,9),"R":(395,325,300,260,8)}
    PICKERS=(820.0,91.0); PACK=(820.0,427.0); EAST=(695.0,294.0); MAIN_Y=294.0

    def _bin(self, loc):
        m=re.match(r"^([EWPR])(\d{2})(\d{2})(\d{2})$", str(loc))
        if not m: return None
        z,ais,col,lev=m.groups(); n=int(ais); x0,y0,w,h,count=self.Z[z]
        # E labels run 8..0 left-to-right; the others run 1..N.
        idx=(8-n) if z=="E" else (n-1)
        idx=max(0,min(count-1,idx)); gap=w/(count+1); x=x0+gap*(idx+1)
        y1=y0+38; y2=y0+h-12; upper=z in ("E","W"); entry_y=y2 if upper else y1
        f=max(.08,min(.96,(int(col)-1)/98)); end_y=y1 if upper else y2
        depth_y=entry_y+(end_y-entry_y)*f
        return {"zone":z,"aisle":f"{z}{n:02d}","column":int(col),"level":int(lev),"x":x,"entry":(x,entry_y),"pick":(x,depth_y)}

    def point(self, loc):
        if loc=="PICKERS": return self.PICKERS
        if loc=="PACK": return self.PACK
        b=self._bin(loc); return b["pick"] if b else self.PACK

    @staticmethod
    def _dedupe(points):
        out=[]
        for p in points:
            p=(float(p[0]),float(p[1]))
            if not out or p!=out[-1]: out.append(p)
        return out

    def _to_main(self, loc):
        """Path from a location to the east-side main-corridor anchor."""
        if loc=="PICKERS": return [self.PICKERS,(820,self.MAIN_Y),self.EAST]
        if loc=="PACK": return [self.PACK,(820,self.MAIN_Y),self.EAST]
        b=self._bin(loc)
        if b: return [b["pick"],b["entry"],(b["x"],self.MAIN_Y),self.EAST]
        return [self.point(loc),self.EAST]

    def _from_main(self, loc):
        if loc=="PICKERS": return [self.EAST,(820,self.MAIN_Y),self.PICKERS]
        if loc=="PACK": return [self.EAST,(820,self.MAIN_Y),self.PACK]
        b=self._bin(loc)
        if b: return [self.EAST,(b["x"],self.MAIN_Y),b["entry"],b["pick"]]
        return [self.EAST,self.point(loc)]

    def route(self,a,b):
        if a==b: return [list(self.point(a))]
        pts=self._dedupe(self._to_main(a)+self._from_main(b)[1:])
        return [[round(x,3),round(y,3)] for x,y in pts]

    def distance(self,a,b):
        pts=self.route(a,b)
        return sum(math.hypot(pts[i+1][0]-pts[i][0],pts[i+1][1]-pts[i][1]) for i in range(len(pts)-1))

    @staticmethod
    def path_distance(points):
        return sum(math.hypot(points[i+1][0]-points[i][0],points[i+1][1]-points[i][1]) for i in range(len(points)-1))

    def route_to_entry(self, a, bin_loc):
        b=self._bin(bin_loc)
        if not b: return self.route(a,bin_loc)
        pts=self._dedupe(self._to_main(a)+[self.EAST,(b["x"],self.MAIN_Y),b["entry"]])
        return [[round(x,3),round(y,3)] for x,y in pts]

    def route_entry_to_bin(self, bin_loc):
        b=self._bin(bin_loc); return [[round(x,3),round(y,3)] for x,y in [b["entry"],b["pick"]]]

    def route_bin_to_entry(self, bin_loc):
        return list(reversed(self.route_entry_to_bin(bin_loc)))

    def route_entry_to(self, bin_loc, dest):
        b=self._bin(bin_loc)
        tail=self._from_main(dest)[1:]
        pts=self._dedupe([b["entry"],(b["x"],self.MAIN_Y),self.EAST]+tail)
        return [[round(x,3),round(y,3)] for x,y in pts]

    def validate_route(self,a,b):
        pts=self.route(a,b)
        if len(pts)<2 and a!=b: raise ValueError(f"No legal PA2 route {a}->{b}")
        # A bin route must touch its aisle entry and bin-depth point.
        for loc in (a,b):
            bb=self._bin(loc)
            if bb:
                required=[tuple(round(v,3) for v in bb["entry"]),tuple(round(v,3) for v in bb["pick"])]
                actual=[tuple(p) for p in pts]
                for p in required:
                    if p not in actual: raise ValueError(f"Route {a}->{b} bypasses aisle geometry at {p}")
        return True

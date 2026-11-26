import re

def bin_level(location):
    # PA2-like bin W074505 -> level 05; unknown locations use level 1.
    m=re.search(r"([A-Za-z])?(\d{2})(\d{2})(\d{2})$", str(location))
    return max(1,int(m.group(4))) if m else 1

def pick_service_seconds(resource, location):
    base=(resource.align_seconds + (bin_level(location)-1)*resource.level_seconds +
          resource.base_pick_seconds + resource.confirm_seconds)
    return resource.effective_seconds(base)

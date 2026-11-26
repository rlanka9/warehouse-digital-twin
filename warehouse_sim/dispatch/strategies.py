class FIFO:
    name="fifo"
    def select(self, resource, tasks, router):
        return min(tasks, key=lambda t:(t.release_time,t.priority,t.id)) if tasks else None

class Nearest:
    name="nearest"
    def select(self, resource, tasks, router):
        return min(tasks, key=lambda t:(router.distance(resource.location,t.location),t.priority,t.release_time,t.id)) if tasks else None

def get_dispatch(name):
    return Nearest() if str(name).lower()=="nearest" else FIFO()

import logging
import os
import threading
from contextlib import contextmanager
from typing import Optional
saxon_version = os.getenv("pysaxon", "HE")
saxon_license = os.getenv("pysaxon_license", "")
logging.info(f"Using SaxonLib {saxon_version}")
try:
    if saxon_version == "PE":
        import saxoncpe as saxonlib
    elif saxon_version == "EE":
        import saxoncee as saxonlib
    else:
        import saxonche as saxonlib
except ImportError:
    logging.error("Unable to import the required PySaxonC version, resorting to PySaxonC-HE")
    import saxonche as saxonlib


# Saxon (GraalVM native image) is not safe for concurrent use, and from saxonche 12.10 on it aborts
# the whole process (native StackOverflowError) when a thread uses it without being attached first
# once another thread already did. `saxon_thread()` serializes the Saxon work and attaches the
# calling thread. Any code running Saxon from a thread other than the one that first used it
# (web workers, thread pools) must go through it.
_saxon_lock = threading.RLock()
_saxon_local = threading.local()
_anchor: Optional[saxonlib.PySaxonProcessor] = None  # first processor ever created: threads attach through it


def _new_processor() -> saxonlib.PySaxonProcessor:
    if saxon_version == "PE":
        return saxonlib.PySaxonProcessor(license=saxon_license)
    elif saxon_version == "PE":
        return saxonlib.PySaxonProcessor(license=saxon_license)
    else:
        return saxonlib.PySaxonProcessor()


def get_processor() -> saxonlib.PySaxonProcessor:
    global _anchor
    processor = _new_processor()
    if _anchor is None:
        _anchor = processor
    return processor


def _thread_op(name: str) -> None:
    """ Run `attach_current_thread` / `detach_current_thread` on the anchor processor.

    In saxonche these are exposed as properties whose getter does the work (reading the attribute
    is the call), not as methods: support both, in case a later release turns them into methods. """
    if _anchor is None:
        return
    attribute = getattr(_anchor, name, None)
    if callable(attribute):
        attribute()


@contextmanager
def saxon_thread():
    """ Exclusive, thread-attached access to Saxon for the duration of the block.

    Re-entrant: nested blocks on the same thread attach/detach only once. Needed around Saxon work
    done from threads (e.g. one block per web request); plain single-threaded scripts do not need it. """
    with _saxon_lock:
        depth = getattr(_saxon_local, "depth", 0)
        if depth == 0:
            _thread_op("attach_current_thread")
        _saxon_local.depth = depth + 1
        try:
            yield
        finally:
            _saxon_local.depth = depth
            if depth == 0:
                _thread_op("detach_current_thread")


def get_xpath_proc(elem: saxonlib.PyXdmNode, processor: saxonlib.PySaxonProcessor) -> saxonlib.PyXPathProcessor:
    """ Builds an XPath processor around a given element, with the default TEI namespace

    :param elem: An XML node, root or not
    :return: XPathProccesor
    """
    if elem is None:
        # Saxon segfaults on a None context instead of raising: fail in Python instead.
        raise TypeError("get_xpath_proc() needs a node as context, got None")
    xpath = processor.new_xpath_processor()
    xpath.declare_namespace("", "http://www.tei-c.org/ns/1.0")
    xpath.set_context(xdm_item=elem)
    return xpath

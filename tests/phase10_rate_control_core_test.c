#include <assert.h>
#include <stdint.h>
#include <string.h>

#include "../firmware/phase10-rate-control-core.h"

struct fake {
    int call;
    int fail_at;
    int fail_at2;
    uint8_t bridge;
    uint32_t rate;
    int reset;
    int resumed;
};

static int pass(struct fake *f) { f->call++; return f->call != f->fail_at && f->call != f->fail_at2; }
static int quiesce(void *p) { struct fake *f=p; f->resumed=0; return pass(f); }
static int reset(void *p, int value) { struct fake *f=p; if (!pass(f)) return 0; f->reset=value; return 1; }
static int bridge(void *p, uint8_t value) { struct fake *f=p; if (!pass(f)) return 0; f->bridge=value; return f->bridge==value; }
static int install(void *p, uint32_t value) { struct fake *f=p; if (!pass(f)) return 0; f->rate=value; return 1; }
static int restart(void *p) { return pass(p); }
static int resume(void *p) { struct fake *f=p; if (!pass(f)) return 0; f->resumed=1; return 1; }

static const struct tt_rate_ops ops = { quiesce, reset, bridge, install, restart, resume };

static void init(struct tt_rate_control *c, struct fake *f) {
    memset(c, 0, sizeof(*c)); memset(f, 0, sizeof(*f));
    c->current_hz=TT_RATE_48K; c->bridge_state=0; f->rate=TT_RATE_48K; f->resumed=1;
}

int main(void) {
    struct tt_rate_control c;
    struct fake f;
    int rc;

    assert(tt_rate_bridge_state(TT_RATE_48K)==0);
    assert(tt_rate_bridge_state(TT_RATE_96K)==1);
    assert(tt_rate_bridge_state(TT_RATE_192K)==3);
    assert(tt_rate_bridge_state(44100)==2);

    init(&c,&f);
    rc=tt_rate_transition(&c,&ops,&f,TT_RATE_96K);
    assert(rc==TT_RATE_OK && c.current_hz==TT_RATE_96K && f.bridge==1 && f.rate==TT_RATE_96K);
    assert(!f.reset && f.resumed && c.completed_epoch==1);

    init(&c,&f);
    assert(tt_rate_transition(&c,&ops,&f,44100)==TT_RATE_INVALID && f.call==0);

    /* Every forward-stage failure must restore exact 48-kHz observable state. */
    for (f.fail_at=1; f.fail_at<=7; f.fail_at++) {
        int fail_at=f.fail_at;
        init(&c,&f); f.fail_at=fail_at;
        rc=tt_rate_transition(&c,&ops,&f,TT_RATE_96K);
        /* A one-shot injected fault leaves rollback operations healthy. */
        assert(rc>=TT_RATE_QUIESCE_FAILED && rc<=TT_RATE_RESUME_FAILED);
        assert(c.current_hz==TT_RATE_48K && c.bridge_state==0);
        assert(f.bridge==0 && f.rate==TT_RATE_48K && !f.reset && f.resumed);
        assert(c.primary_error!=0 && c.rollback_error==0 && !c.busy);
    }

    /* Failed quiescence cannot authorize touching reset, straps, or clocks. */
    init(&c,&f); f.fail_at=1;
    rc=tt_rate_transition(&c,&ops,&f,TT_RATE_96K);
    assert(rc==TT_RATE_QUIESCE_FAILED && f.call==2);
    assert(f.bridge==0 && f.rate==TT_RATE_48K && !f.reset);

    /* A second fault during rollback is surfaced and never reported as safe. */
    init(&c,&f); f.fail_at=3; f.fail_at2=4;
    rc=tt_rate_transition(&c,&ops,&f,TT_RATE_96K);
    assert(rc==TT_RATE_ROLLBACK_FAILED);
    assert(c.primary_error==TT_RATE_BRIDGE_FAILED);
    assert(c.rollback_error==TT_RATE_ROLLBACK_FAILED && !c.busy);

    init(&c,&f); c.busy=1;
    assert(tt_rate_transition(&c,&ops,&f,TT_RATE_96K)==TT_RATE_BUSY && f.call==0);
    return 0;
}

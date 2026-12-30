"""Synthetic mixed panel. Exercises the actual stdio server without private project data."""
from hashlib import sha256
from pathlib import Path
import base64
import gzip
import json
import re
import shutil
import subprocess
import unittest
import test_mcp


def source():
    text = 'Два трёхфазных источника, раздельное и совместное питание секций.'
    spec = dict(file='example.txt', sha256=sha256(text.encode()).hexdigest(),
                edition='demo-1', sheet='Design', date='2026-01-01')
    row = dict(row=2, id='R01', text=text, rest='', area='Electrical', lead='',
               mode='input', source='example.txt', locator='1', scope='direct',
               groups=['POWER'], reason='Граница ввода')
    return dict(name='Specification', source=spec, records=[row], criteria=[])


def function(key, zone, tie=False):
    duty = {'id':key, 'class':'tie' if tie else 'entry', 'title':key,
            'domain':'AC415', 'zone':zone, 'phase':'3L', 'poles':4,
            'tag':'CB'+key, 'amps':63, 'trip':50, 'curve':'C', 'refs':['R01']}
    if tie:
        duty.update(fast=True, separate=True)
    return dict(id=key, title=key, applies=['R01'], duties=[duty])


class PanelProtocol(test_mcp.Protocol):
    # Inherit transport helpers only. The parent tests are already collected.
    test_mcp_guardrails_and_reoptimize = None
    test_background_finishes_without_any_more_messages = None
    test_background_search_and_timed_replay = None

    def pin(self, name):
        r = self.tool('inspect', name=name)
        return {k:r[k] for k in ('name', 'revision', 'fingerprint')}

    def register(self):
        self.setup_check()
        self.tool('panel_register', **source())
        return self.pin('Specification')

    def test_pin_and_graph_guard(self):
        ref = self.register()
        base = function('LEFT', 'A')
        for wrong in [dict(graph=[]), dict(nets=[]), dict(contacts=[]),
                      dict(applies=['ABSENT']), dict(duties=[dict(base['duties'][0], left='x')]),
                      dict(duties=[dict(base['duties'][0], trip=64)])]:
            self.tool('panel_module', err=True, name='Bad', register=ref, module={**base, **wrong})
        self.tool('panel_module', err=True, name='Bad', register=dict(ref, fingerprint='0'*64), module=base)
        self.tool('panel_module', name='Left', register=ref, module=base)
        pin = self.pin('Left')
        self.tool('panel_assemble', err=True, name='Twice', parents=[pin, pin], settings={})
        self.tool('panel_assemble', err=True, name='Override', parents=[pin], settings={'network':[]})

    def test_no_external_supply(self):
        ref = self.register()
        modules = [function('LEFT','A'), function('RIGHT','B'), function('JOIN','A',True)]
        parents = []
        for module in modules:
            name = 'Feed '+module['id']
            self.tool('panel_module', name=name, register=ref, module=module)
            parents.append(self.pin(name))
        self.project('panel_assemble', parents=parents, settings={})
        build = self.project('compile')
        self.assertTrue(build['summary']['passed'])
        self.assertFalse(build['summary']['manufacturing'])
        self.assertEqual(build['summary']['flow']['sources'], {'ok':12,'total':12})
        net = self.project('panel_read', section='network', build_id=build['build'])['data']
        arcs = [a for a in net['arcs'] if a['service']=='JOIN']
        self.assertEqual(len(arcs),8)
        self.assertEqual({x['kind'] for x in arcs}, {'breaker','contactor'})
        self.assertEqual(len({x['id'] for x in arcs}),8)
        for q in [a for a in arcs if a['kind']=='breaker']:
            fast = [a for a in arcs if a['kind']=='contactor' and a['left']==q['right']]
            self.assertEqual(len(fast),1)
            self.assertEqual(q['pole'],fast[0]['pole'])
        self.project('panel_propose', err=True, parent=1, note='forbidden', impact='x', graph={})
        self.assertEqual(self.project('inspect')['revision'],1)
        verified = self.project('verify', build_id=build['build'])
        self.assertTrue(verified['current'] and verified['replay'])
        self.assertFalse(verified['stage_diff'])
        for invalid in ({'duty':'MISSING'}, {'first':['LEFT','LEFT']},
                        {'power_order':['part','part','all']}, {'wires':[]}, {'actions':[]}):
            self.project('report', err=True, build_id=build['build'], view_rules=invalid)
        layout = dict(power_start='part', first=['JOIN'], duty='JOIN', sort='module',
                      power_order=['part','main','all'])
        report = self.project('report', build_id=build['build'], view_rules=layout)
        raw = Path(report['path']).read_bytes()
        self.assertEqual(sha256(raw).hexdigest(), report['sha256'])
        data = re.search(r'<script [^>]*id="model"[^>]*>([^<]+)</script>',raw.decode())
        self.assertIsNotNone(data)
        model = json.loads(gzip.decompress(base64.b64decode(data[1])))
        self.assertEqual(model['identity'], build['identity'])
        self.assertEqual(model['data']['network'], net)
        self.assertEqual(model['view_rules'], layout)
        self.assertEqual(report['view_rules'], layout)
        self.assertEqual(model['viewer_version'], report['viewer_version'])
        self.assertEqual(len(model['parents']),len(parents))
        self.assertFalse(model['summary']['release']['physical_approval'])


class PanelViewer(unittest.TestCase):
    def test_compare_exposes_observed_width_and_no_command_separately(self):
        from engine.view_facts import observation
        def sample(parts):
            return observation(dict(kind='pulse_order',result=dict(orders=parts)))
        self.assertEqual(sample([]),{})
        muted=dict(seen=False,passed=True,segments=[])
        absent=sample([muted])
        self.assertEqual(absent['mode'],'inhibited')
        self.assertNotIn('unit',absent)
        self.assertNotIn('reading',sample([dict(first='X',segments=[])]))
        y=sample([muted,dict(first='B',seen=True,passed=False,
                            segments=[dict(width_ms=25),dict(width_ms=0,passed=False)])])
        self.assertEqual((y['mode'],y['reading'],y['unit']),('pulse',0,'мс'))
        self.assertEqual(y['orders'][1]['first'],'B')
        self.assertEqual(len(y['orders'][1]['segments']),2)

    def test_contact_projection_distinguishes_allocations_and_numbering(self):
        from engine.view_facts import components
        def device(owner, pin):
            return components(dict(bodies=[dict(id=owner,driver='X',article='type')],
                wire_contacts=[dict(id='arm',group_no=1,kind='no',pins=['11',pin],
                                    owner=owner,left='S',right='N',drive='X',output='Y')],
                group_usage=[dict(contacts=['arm'],targets=['Y','Z'],assigned=True),
                             dict(contacts=['input'],group=2,owner='B',targets=['Y'],feeds=[owner])]))
        x,y,z=device('A.1','14'),device('A.2','14'),device('A.2','24')
        self.assertEqual(x['bodies']['A.1']['occupancy'],y['bodies']['A.2']['occupancy'])
        self.assertNotEqual(y['bodies']['A.2']['occupancy'],z['bodies']['A.2']['occupancy'])
        self.assertEqual(x['contacts']['arm']['targets'],['Y','Z'])
        self.assertEqual(x['pickups']['input']['feeds'],['A.1'])

    def test_view_preserves_gate_structure_and_ports(self):
        from engine.panel_view import drawing_terms, drawing_stencils
        logic = {'CMD': {'expr': 'ARM & (AUTO | LOCAL)', 'required': '~LOCK',
                         'reset': 'STOP | (~VOLT & RUN)'}, 'DRAFT': {'expr': 'X +'}}
        terms = drawing_terms({'logic': logic})
        self.assertEqual(terms['CMD'], {'expr': ('&','ARM',('|','AUTO','LOCAL')),
                         'required': ('!','LOCK'), 'reset': ('|','STOP',('&',('!','VOLT'),'RUN'))})
        self.assertEqual(terms['DRAFT'], {})
        self.assertEqual(logic['CMD']['required'], '~LOCK')
        signs = drawing_stencils()
        for key in ('g755_co', 'g755_no', 'g755_nc', 'g755_co_neutral', 'g756_coil',
                    'g756_slow_on', 'g756_slow_off', 'g721_move_motor_dashed', 'g755_contactor_no',
                    'breaker', 'lamp', 'g767_diff', 'g767_q_delta'):
            self.assertTrue(signs[key]['draw'], key)
        self.assertEqual(len(signs['g755_co']['pins']), 3)
        self.assertNotEqual(signs['g755_no']['draw'], signs['g755_nc']['draw'])

    def test_moment_uses_all_signals_instead_of_first_occurrence(self):
        from engine.panel_view import sample_index
        data = dict(sample_intervals=[{'case':'START'}, {'case':'ALARM'}, {'case':'UNKNOWN'}],
                    frame_signals=['A','B'], frames=[dict(seq=8, flags='0100'),dict(seq=9,flags='0101')],
                    scenarios=[dict(id='START',duration=8,trace=[dict(t=0,delta={'A':1})]),
                               dict(id='ALARM',duration=30,trace=[dict(t=0,delta={'A':1,'B':1}),
                                    dict(t=12,delta={'B':0}),dict(t=13,delta={'A':0})]),
                               dict(id='UNKNOWN',duration=8,uncertain=True,trace=[dict(t=0,delta={'A':1})])])
        links = sample_index(data)
        self.assertEqual(links['START']['steps'], [[0,8]])
        self.assertEqual(links['ALARM']['steps'], [[0,9],[12,8],[13,None]])
        self.assertNotIn('UNKNOWN',links)

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js to exercise the viewer')
    def test_permit_link_needs_a_matching_fault_free_frame(self):
        viewer = (test_mcp.PLUGIN/'ui'/'cad-permits.js').read_text(encoding='utf8')
        # Only supply the API visible to the renderer. Do not infer state from a label.
        fixture = r"""
        const assert = require('node:assert/strict');
        const opts={permitRow:0,seq:5}, circuit={OUT:{}};
        const M={modules:[{measures:[{id:'BALANCER', values:{
            HEALTH:'H',STOP_OK:'OK',SENSOR:'S',BLOCK:'A',BLOCK2:'B',PERMIT1:'X',PERMIT2:'Y',CUT:'OUT'
        }}]}]};
        const row={comm:true,stop:false,headroom:true,first:true,second:false,actual:[true,false,false]};
        const D={sized_dispatch_permit:[row],frame_signals:['OUT','H','OK','X','Y','S','A','B'],frames:[]};
        function jump(t,m){assert.equal(t,'control');assert.equal(m,'ALL')}
        const record=(seq,bits,faults=[])=>({seq,faults,flags:bits.split('').map(v=>'0'+v).join('')});
        D.frames=[record(5,'11110110'),record(6,'01010110'),record(7,'01110110',['fault'])];
        permitView.follow('OUT');
        assert.equal(opts.pathLink,undefined);
        D.frames.push(record(8,'01110110'));
        permitView.follow('OUT');
        assert.deepEqual(opts.pathLink,{signal:'OUT',seq:8,branch:'ALL'});
        delete opts.pathLink;
        D.frame_signals[6]='Z';
        permitView.follow('OUT');
        assert.equal(opts.pathLink,undefined);
        """
        subprocess.run([shutil.which('node'), '-'], input=(viewer+'\n'+fixture).encode('utf8'),
                       check=True, timeout=15)

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js to exercise the viewer')
    def test_contacts_in_the_picker_are_specific_to_the_card(self):
        viewer = '\n'.join((test_mcp.PLUGIN/'ui'/name).read_text(encoding='utf8')
                           for name in ('cad-picker.js', 'cad-products.js', 'cad-library.js'))
        fixture = r"""
        const assert = require('node:assert/strict');
        const syms = Object.fromEntries(['g755_co','g755_co_neutral','g755_no','g755_nc','g756_coil']
          .map(key=>[key,{box:[0,0,10,10],draw:[1],title:key}]));
        const aux = {kind:'B_ITEM',title:'Socomec ATyS d M',article:'13091001'};
        const switcher = {...aux,article:'93232010'};
        const relay = {kind:'GUIDED',related:['g756_coil','g755_no','g755_nc','g755_co'],
          groups:[['11','12',null],['33',null,'34']]};
        const counts = {...relay,groups:[],data:{ports:{contact_groups:[{kind:'2NO+1NC'},{kind:'SEMICONDUCTOR'}]}}};
        const keaz = {kind:'AUX_CONTACT',article:'309091',maker:'КЭАЗ',title:'OptiDin BM63-МССК 2-ОМ4',
          data:{pins:[['11'],['12'],['14']]},related:['g755_co','g755_no','g755_nc']};
        const inputs=[aux,switcher,relay,counts,keaz],before=JSON.stringify(inputs);
        const view=cadLibrary.lookup(inputs,syms,{}),idx=cadLibrary.shapeIndex(inputs,view,syms,{},String);
        assert.deepEqual(view(aux).signs,['g755_co','g755_co','g755_co']);
        assert.deepEqual(view(switcher).signs,['g755_co_neutral']);
        assert.equal(cadProducts.get({...aux,maker:'Other'}),undefined);
        assert.equal(cadProducts.get({...aux,title:'Other'}),undefined);
        assert.equal(cadProducts.get({...aux,kind:'COIL'}),undefined);
        assert.equal(cadProducts.get({...aux,article:'13091001-A'}),undefined);
        assert.deepEqual(view(relay).signs,['g756_coil','g755_no','g755_nc']);
        assert.deepEqual(view(counts).signs,view(relay).signs);
        assert.ok(view(keaz).caution);
        assert.deepEqual(cadLibrary.terminals(keaz),['11','12','14']);
        assert.deepEqual(inputs.filter(x=>idx.includes(x,'g:g755_co')),[aux,keaz]);
        assert.match(idx.list.find(([k])=>k==='g:g755_co')[1],/ · 2$/);
        assert.equal(JSON.stringify(inputs),before);
        """
        subprocess.run([shutil.which('node'), '-'], input=(viewer+'\n'+fixture).encode('utf8'),
                       check=True, timeout=15)

    @unittest.skipUnless(shutil.which('node'), 'Requires Node.js to exercise the viewer')
    def test_selection_preserves_channel_and_signal(self):
        viewer = '\n'.join((test_mcp.PLUGIN/'ui'/name).read_text(encoding='utf8')
                           for name in ('cad-picker.js', 'cad-library.js', 'cad-tools.js'))
        fixture = r"""
        const assert = require('node:assert/strict');
        const caseRow=(id,profile)=>({id,title:'Transfer',profile});
        const a=caseRow('TEST_A'),b=caseRow('TEST_B');
        assert.deepEqual(trialChoices([b,a]),[['TEST_B','B · Transfer','TEST_A'],['TEST_A','A · Transfer','TEST_B']]);
        for (const r of [[a],[a,caseRow('ALT_B')],[a,caseRow('TEST_B','SLOW')],[a,b,caseRow('OTHER')]]){
          const items=trialChoices(r);
          assert.ok(items.every(x=>!x[2]));
          assert.equal(new Set(items.map(x=>x[1])).size,r.length);
        }
        const frame={flags:'0001FF'};
        assert.deepEqual([0,1,2,3,-1].map(i=>outputValue(frame,i)),[0,1,null,null,null]);
        const syms={a:{title:'F',family:'dimensions'},b:{title:'F',family:'electrical'},c:{title:'D'}};
        const src=[{signs:['a','b']},{signs:['c']},{signs:[],role:'diode',reason:'D'}];
        const f=cadLibrary.shapeIndex(src,x=>x,syms,{},String);
        assert.equal(new Set(f.list.map(x=>x[1])).size,4);
        assert.equal(f.includes(src[1],'f:diode'),false);
        assert.equal(f.includes(src[2],'g:c'),false);
        """
        subprocess.run([shutil.which('node'), '-'], input=(viewer+'\n'+fixture).encode('utf8'),
                       check=True, timeout=15)

    def test_identical_board_in_server_and_export(self):
        from engine.panel_view import template
        code = []
        for hosted in (False, True):
            page = template('model', 'parts', 'glyphs', hosted).decode('utf8')
            # Check the rendered document, including the exact bytes allowed to run.
            script, = re.findall(r'<script>(.*?)</script>', page, re.S)
            digest = base64.b64encode(sha256(script.encode('utf8')).digest()).decode('ascii')
            self.assertIn("script-src 'sha256-" + digest + "'", page)
            self.assertIn("connect-src 'self'" if hosted else "connect-src 'none'", page)
            for name in ('drafting.js', 'drafting-circuit.js', 'drafting.css', 'navigation.js', 'navigation.css',
                         'origin.js', 'origin.css', 'cad-details.css', 'cad-tools.js','junctions.js',
                         'role-signs.js', 'logic-field.js', 'bus-field.js',
                         'power-graph.js', 'pole-view.js', 'interval-plot.js', 'compare-data.js', 'compare.js','compare.css',
                         'cad-picker.js', 'cad-marks.js', 'cad-controls.js', 'cad-sheets.js', 'cad-library.js',
                         'cad-ink.js', 'cad-products.js',
                         'cad-readings.js', 'cad-permits.js', 'cad-picker.css', 'cad-surface.css'):
                asset = (test_mcp.PLUGIN/'ui'/name).read_text(encoding='utf8')
                self.assertEqual(page.count(asset), 1, name)
            self.assertEqual(page.count('id="work"'), 1)
            for item in ('sections', 'viewStrip', 'nav', 'viewSearch', 'allviews', 'directory', 'locate', 'destinations'):
                self.assertEqual(page.count('id="' + item + '"'), 1, item)
            # Search stays beside the scrolling tabs, even when the toolbar has no controls.
            strip = page.split('id="viewStrip"', 1)[1].split('</div>', 1)[0]
            self.assertLess(strip.index('</nav>'), strip.index('id="viewSearch"'))
            self.assertNotIn('id="bar"', strip)
            self.assertNotIn('<details', page)
            for group in ('Устройство', 'Библиотека', 'Симуляция', 'Электрика', 'Оптимизация', 'Проект'):
                self.assertIn("['" + group + "',", script)
            code.append(script)
        self.assertEqual(*code)


class SupplyEnvelopes(test_mcp.LocalCase):
    def test_interior_maximum_and_breakpoints(self):
        import numpy as np
        from engine.panel_electric import Power
        model = object.__new__(Power)
        # ||5 - u - 1/u|| peaks at u=1, so an endpoint-only check fails.
        def sample(t):
            return np.array([[5-t-1/t, 0., 0.],[3.-abs(t-.96), 0., 0.]])
        peak, at, _ = model.envelopes(.89, 1.08, None, sample=sample, pivots=[.96,.96,1.025])
        np.testing.assert_allclose(peak,[3.,3.],atol=1e-8)
        np.testing.assert_allclose(at,[1.,.96],atol=1e-7)
        self.assertGreater(peak[0],max(sample(.89)[0,0],sample(1.08)[0,0]))

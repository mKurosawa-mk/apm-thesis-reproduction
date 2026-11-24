"""Structural checks for root-parallel wrapper. No C++ changes or network needed."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from audit_lib import build_apm, parse_seed, pattern_inventory, write_engine_inputs
from parallel_lib import (chunk_paths, create_chunk_inputs, expected_chunk_text,
                          inspect_chunked_stage, root_ranges, verify_chunk_inputs)

class TestParallel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seed=parse_seed(ROOT/'examples'/'seed_teacher_20260918.json')
        cls.n=cls.seed['P']*cls.seed['L']
        cls.matrices=build_apm(cls.seed)
        cls.inventory=pattern_inventory(ROOT/'vendor'/'kurosawa_p192_distance_20260918'/'patterns_girth6.txt',14)

    def populate(self, folder, chunk_size=576):
        write_engine_inputs(folder,self.matrices,self.n)
        chunks=create_chunk_inputs(folder,'X','lower',self.n,chunk_size)
        return chunks

    def test_partition_no_overlap_no_gap(self):
        for size in (1,7,128,576,1024,2304,4096):
            pieces=root_ranges(self.n,size)
            self.assertEqual([v for a,b in pieces for v in range(a,b)],list(range(self.n)))

    def test_chunk_input_uses_same_matrix(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            self.assertEqual(len(chunks),4)
            verify_chunk_inputs(td,'X','lower',chunks,self.n,576)
            full=(Path(td)/'X'/'allroots.txt').read_text()
            for i,chunk in enumerate(chunks):
                inp,_,_=chunk_paths(td,'X','lower',i)
                self.assertEqual(inp.read_text(),expected_chunk_text(full,i*576,(i+1)*576,self.n))
                self.assertEqual(chunk['root_count'],576)

    def test_reject_missing_root_chunk(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            with self.assertRaises(ValueError):
                verify_chunk_inputs(td,'X','lower',chunks[:-1],self.n,576)

    def test_reject_duplicate_chunk_metadata(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            chunks[1]['roots_start']=0
            with self.assertRaises(ValueError):
                verify_chunk_inputs(td,'X','lower',chunks,self.n,576)

    def test_reject_edited_root_line(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            path,_,_=chunk_paths(td,'X','lower',2)
            txt=path.read_text()
            path.write_text(txt.replace('1152 1153 ', '1152 1152 ',1))
            with self.assertRaises(ValueError):
                verify_chunk_inputs(td,'X','lower',chunks,self.n,576)

    def fake_finished(self,folder,chunks,timeout_index=None):
        for i,chunk in enumerate(chunks):
            _,rec,log=chunk_paths(folder,'X','lower',i)
            if timeout_index==i:
                rec.write_text('')
                log.write_text('TIMEOUT w=4 completed_patterns=0\n')
                chunk['exit_code']=3
            else:
                rec.write_text(json.dumps({'weight':4,'patterns_completed':self.inventory[4],
                       'nodes':5*(i+1),'embeddings':0,'filtered':0,'stabilizers':0,'found':False})+'\n')
                log.write_text('COMPLETED w=4 patterns=1\nTOTAL_SECONDS 0.1\n')
                chunk['exit_code']=0

    def test_aggregate_completed_chunks(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            self.fake_finished(td,chunks)
            info=inspect_chunked_stage(td,'X','lower',{'max_weight':4,'chunks':chunks},
                                        self.inventory,self.matrices,self.n,576)
            self.assertEqual(info['status'],'PASS_FULL_SEARCH')
            self.assertEqual(info['certified_lower_bound'],6)
            self.assertEqual(info['aggregated_complete_weight_metrics']['4']['nodes'],50)
            self.assertEqual(info['root_count'],2304)

    def test_one_incomplete_chunk_never_passes(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            self.fake_finished(td,chunks,timeout_index=2)
            info=inspect_chunked_stage(td,'X','lower',{'max_weight':4,'chunks':chunks},
                                        self.inventory,self.matrices,self.n,576)
            self.assertEqual(info['status'],'INCOMPLETE')
            self.assertIsNone(info['certified_lower_bound'])

    def test_missing_results_is_not_success(self):
        with tempfile.TemporaryDirectory() as td:
            chunks=self.populate(td)
            self.fake_finished(td,chunks)
            _,rec,_=chunk_paths(td,'X','lower',1)
            rec.unlink()
            result=inspect_chunked_stage(td,'X','lower',{'max_weight':4,'chunks':chunks},
                                         self.inventory,self.matrices,self.n,576)
            self.assertEqual(result['status'],'INCOMPLETE')
            self.assertIsNone(result['certified_lower_bound'])

if __name__=='__main__':
    unittest.main(verbosity=2)

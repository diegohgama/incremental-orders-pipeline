import sqlite3
import tempfile
import unittest
from pathlib import Path
from pipeline import load, report, check


class OrdersTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        load(self.db, 'data/01.csv')

    def rows(self):
        return self.db.execute('SELECT * FROM daily ORDER BY day').fetchall()

    def batch(self, lines):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'batch.csv'
            path.write_text('id,revision,day,cents,status\n'+lines, encoding='utf8')
            return load(self.db, path)

    def test_initial(self):
        self.assertEqual(self.rows(), [('2026-11-27',2,20000),('2026-11-28',1,5500)])

    def test_cancel_move_and_late(self):
        stats = load(self.db, 'data/02.csv')
        self.assertEqual(stats, dict(read=4, duplicate=1, late=1, applied=2, days=2))
        self.assertEqual(self.rows(), [('2026-11-28',2,14500)])

    def test_replay(self):
        load(self.db, 'data/02.csv')
        state = self.rows()
        self.assertEqual(load(self.db, 'data/02.csv')['duplicate'],4)
        self.assertEqual(self.rows(), state)

    def test_rollback(self):
        before = self.rows()
        with self.assertRaises(ValueError):
            self.batch('X,1,2026-11-29,400,paid\nA,1,2026-11-27,42,paid')
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM events').fetchone()[0],3)
        with self.assertRaisesRegex(ValueError,'Alerta'):
            report(self.db,24)

    def test_invalid_inputs(self):
        for line in ['', 'A,2,2026-02-30,1,paid','B,2,2026-11-27,-1,paid',
                     'C,3,2026-11-28,55,unknown',',1,2026-12-01,2,paid']:
            with self.subTest(line=line), self.assertRaises(ValueError):
                self.batch(line)

    def test_stale(self):
        self.db.execute("UPDATE runs SET ts=datetime('now','-25 hours')")
        with self.assertRaisesRegex(ValueError,'Alerta'):
            report(self.db,24)

    def test_drift(self):
        self.db.execute('UPDATE daily SET revenue=0')
        with self.assertRaisesRegex(ValueError,'Divergência'):
            check(self.db)

    def test_out_of_order(self):
        self.batch('D,2,2026-12-01,200,cancelled\nD,1,2026-12-01,200,paid')
        self.assertEqual(len(self.rows()),2)
        self.assertEqual(self.db.execute("SELECT status FROM orders WHERE id='D'").fetchone()[0],'cancelled')

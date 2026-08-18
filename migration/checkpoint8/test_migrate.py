import importlib.util
import unittest
from pathlib import Path


SPEC = importlib.util.spec_from_file_location("checkpoint8_migrate", Path(__file__).with_name("migrate.py"))
MIGRATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATE)


class VectorIndexSqlTests(unittest.TestCase):
    def test_source_vector_definition_becomes_valid_standalone_ddl(self):
        sql = MIGRATE.vector_index_sql("memories", "idx_memories_embedding (embedding vector_l2_ops)")
        self.assertEqual(
            sql,
            'CREATE VECTOR INDEX "idx_memories_embedding" ON public."memories" (embedding vector_l2_ops)',
        )
        self.assertNotIn("((embedding vector_l2_ops))", sql)


if __name__ == "__main__":
    unittest.main()

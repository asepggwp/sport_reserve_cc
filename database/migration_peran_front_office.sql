-- Menambah peran front_office pada tabel users.
BEGIN;

ALTER TABLE "users" DROP CONSTRAINT IF EXISTS "users_role_check";
ALTER TABLE "users" ADD CONSTRAINT "users_role_check"
    CHECK (((role)::text = ANY ((ARRAY['admin'::character varying, 'front_office'::character varying, 'customer'::character varying])::text[])));

COMMIT;

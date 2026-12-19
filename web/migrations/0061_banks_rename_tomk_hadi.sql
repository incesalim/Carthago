-- 0061: T.O.M. Katılım Bankası is now HADİ Katılım Bankası.
--
-- Trade-name change registered 2026-11-19 (Istanbul Trade Registry, TTSG
-- 11712), disclosed on KAP 2026-11-20; BDDK's institution list carries the new
-- name. The ticker stays TOMK: it keys every D1 row and the /banks/TOMK URL,
-- and re-keying would rewrite those rows for no change in any figure.
--
-- One row. The web reads display names from web/app/lib/bank_names.ts; this
-- keeps the dimension (read by /regulation and the admin filing season) in step.

UPDATE banks
   SET name = 'Hadi Katılım',
       name_tr = 'HADİ KATILIM BANKASI A.Ş.'
 WHERE ticker = 'TOMK';

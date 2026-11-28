# ML-KEM: port to EasyCrypt r2026.10

The recorded run produced `MLWE_PKE_Hash.ec` under EasyCrypt r2026.06. One
proof line changes for r2026.10; no statement, axiom or dependency changes,
no lemma is added, and the file still has no `admit`.

| Line | Lemma | Why |
|---|---|---|
| 1135 | `mlkem_list_other_bound` | In pHL, `rnd` now leaves the non-negativity of the bound as a separate goal. `rnd; skip` also ran `skip` on that goal and failed. The goal, `0 <= qb%r * eps_msg`, is closed from hypotheses already in context. |

```diff
@@ -1132,7 +1132,7 @@
   byphoare (_ : true ==> res.`2 \in res.`3) => //.
   proc.
   seq 4 : (size ll <= qb) 1%r (qb%r * TT.PKE.eps_msg) 0%r 0%r => //.
-  + rnd (mem ll); skip; progress.
+  + rnd (mem ll); last by move=> &hr; smt(). skip; progress.
     have hh := mlkem_plaintext_list_mass ll{hr}.
     have hb : (size ll{hr})%r <= qb%r by rewrite Real.le_fromint.
     have hm := StdOrder.RealOrder.ler_wpmul2r _ heps _ _ hb.
```

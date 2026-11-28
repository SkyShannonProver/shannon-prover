# ChaChaPoly: port to EasyCrypt r2026.10

The recorded run produced `chacha_poly.ec` under EasyCrypt r2026.06. Eleven
proof lines change for r2026.10, all between the `SCRATCHPAD BEGIN` and
`SCRATCHPAD END` markers, where the agent's helper declarations are. No
statement, axiom or dependency changes, no lemma is added, and the file still
has no `admit`.

- Line 1519: function composition `\o` is no longer unfolded automatically,
  so the proof unfolds it.
- The other ten: the pHL tactics `hoare`, `bypr`, `rnd`, `conseq`, and the
  automatic step that closes a `phoare` goal whose precondition is `false`,
  now also ask for the bound to be non-negative. Each bound is a product or
  maximum of non-negative quantities, and each new goal is closed with the
  lemmas the proof already used (`ge0_pr1_poly_out`, `ge0_pr_zeropol`,
  `size_ge0`, `ge0_qdec`).

```diff
@@ -1516,7 +1516,7 @@
 proof.
 have -> : (fun (b:block) => poly1305 (mk_rs b).`1 (mk_rs b).`2 q)
         = ((fun (rs:poly_in*poly_out) => poly1305 rs.`1 rs.`2 q) \o mk_rs).
-+ by apply fun_ext.
++ by apply fun_ext => b; rewrite /(\o).
 rewrite -dmap_comp dmap_dblock_mk_rs dprod_dlet dmap_dlet.
 have -> : (fun (r:poly_in) =>
              dmap (dlet dpoly_out (fun (s:poly_out) => dunit (r,s)))
@@ -2438,10 +2438,10 @@
 proof.
 elim/natind: n.
 + move=> n hn hn0; proc; rcondf 1; first by auto; smt().
-  hoare; first by move=> &hr _; smt(ge0_pr1_poly_out).
+  hoare; first by move=> &hr; smt(ge0_pr1_poly_out).
   by auto; smt().
 move=> n hn ih _.
-bypr => &hr [hk hb].
+bypr => &hr; split; [smt(ge0_pr1_poly_out) | move=> [hk hb]].
 have -> : Pr[Toy3.loop(k{hr}, b{hr}) @ &hr : res] = Pr[Toy3.step(k{hr}, b{hr}) @ &hr : res].
 + by byequiv loop_step.
 byphoare (_: k = n+1 /\ !b ==> res) => //.
@@ -2449,7 +2449,7 @@
 rcondt 2; first by auto; smt().
 seq 2 : (b || (x = witness)) pr1_poly_out 1%r 1%r (n%r*pr1_poly_out) (k = n+1 /\ !b).
 + by auto.
-+ rnd; wp; skip => /> &hr0 hb0.
++ rnd; [wp; skip => /> &hr0 hb0 | smt(ge0_pr1_poly_out)].
   done.
 + by conseq (_: _ ==> true).
 + by conseq (_: _ ==> true).
@@ -3018,10 +3018,10 @@
 proof.
 elim: l.
 + move=> lcv lgv lencv _ _; proc; rcondf 1; first by auto.
-  hoare; first by move=> &hr _; smt(size_ge0 ge0_pr_zeropol ge0_pr1_poly_out).
+  hoare; first by move=> &hr; smt(size_ge0 ge0_pr_zeropol ge0_pr1_poly_out).
   by auto.
 move=> nn l ih lcv lgv lencv huniq hcond.
-bypr => &hr hpre.
+bypr => &hr; split; [smt(size_ge0 ge0_pr_zeropol ge0_pr1_poly_out) | move=> hpre].
 have -> : Pr[Lp(RO).loop(ns{hr}, forged{hr}) @ &hr : res]
         = Pr[Lp(RO).step(ns{hr}, forged{hr}) @ &hr : res].
 + by byequiv Lp_loop_step.
@@ -3040,7 +3040,7 @@
 + inline RO.get; auto => /> *; smt(mem_set).
 + inline RO.get.
   rcondt 5; first by auto; smt().
-  wp; rnd; auto => /> *.
+  wp; rnd; [auto => /> * | smt(size_ge0 ge0_pr_zeropol ge0_pr1_poly_out)].
   rewrite (mu_eq dblock _ (fun (x0:block) => ftest lgv lcv lencv nn x0)).
   + by move=> z; rewrite get_set_sameE.
   by apply ftest_bound; apply hcond; rewrite in_cons.
@@ -3235,7 +3235,7 @@
 proof.
 have hu : uniq (undup (map (fun (c0:ciphertext) => c0.`1) lcv)) by apply undup_uniq.
 rewrite -size_filter_all.
-bypr => &hr hpre.
+bypr => &hr; split; [smt(size_ge0 ge0_pr_zeropol ge0_pr1_poly_out) | move=> hpre].
 have hcond : forall nn, condN lgv lcv lencv nn by smt().
 have hc2 : forall nn, nn \in undup (map (fun (c0:ciphertext) => c0.`1) lcv) =>
              condN lgv lcv lencv nn by move=> nn _; apply hcond.
@@ -3263,7 +3263,7 @@
 conseq (G5endB_bound lcv lgv lencv) (G5endB_noBad1 true).
 + smt().
 + smt().
-move=> &hr hp.
+move=> &hr; split; [smt(ge0_qdec ge0_pr_zeropol ge0_pr1_poly_out) | move=> hp].
 have h0 : 0%r <= maxr pr_zeropol pr1_poly_out by smt(ge0_pr_zeropol ge0_pr1_poly_out).
 have hs : (size lcv)%r <= qdec%r by smt().
 smt(RealOrder.ler_wpmul2r).
@@ -3486,7 +3486,7 @@
         1%r pr1_poly_out 0%r 1%r.
 + done.
 + done.
-+ wp; rnd; skip => /> &hr h1 h2.
++ wp; rnd; [skip => /> &hr h1 h2 | smt(ge0_pr1_poly_out)].
   apply (RealOrder.ler_trans (mu dpoly_out (pred1 ((dqj j lcv).`4)))).
   + by apply mu_sub => t /=; rewrite /Ej /pred1 mem_set; smt().
   by rewrite pr1_poly_outE.
@@ -3562,7 +3562,7 @@
   exists* p; elim* => pv.
   call (Orc5u_enc_pres j lcv lgv b pv.`1).
   by auto; rewrite /Ejc /check_plaintext; smt(b2i_ge0 b2i_le1).
-+ by conseq (_: false ==> _).
++ by conseq (_: false ==> _); auto; smt(ge0_pr1_poly_out).
 + by move=> c; conseq (_: false ==> _).
 by move=> b c; conseq (Orc5u_dec_Ej j b c hj).
 qed.
```

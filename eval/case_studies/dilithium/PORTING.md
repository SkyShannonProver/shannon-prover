# Dilithium: port to EasyCrypt r2026.10

The recorded run produced `Dilithium.ec` under EasyCrypt r2026.06, on a
supplied formalization of 24 files. Under r2026.10 that formalization no longer
loads, and four proof steps of `Dilithium.ec` need a new side goal. Every file
keeps its line count, so each declaration stays on its recorded line.

## Supplied files: `PolyReduce.ec` and `ZqRounding.eca`

`PolyReduce.ec` is a copy of an older EasyCrypt `PolyReduce` theory. Two of its
clones overrode a subtype with an abstract type: `qT` (the quotient type) with
`polyXnD1`, and `zmod` (the subtype of `int` in `ZModRing`) with `Zp`.
EasyCrypt r2026.07 fixed a soundness bug in clone overrides of subtypes
([EasyCrypt pull request 1062](https://github.com/EasyCrypt/easycrypt/pull/1062))
and rejects both. They are rewritten as EasyCrypt rewrote its own
`theories/algebra/PolyReduce.ec`: the quotient clone renames `qT` to `polyXnD1`
(and `piK` to `piK'`, to avoid a name clash), and `PolyReduceZp` clones
`ZModRing` without overriding `zmod`, defining `type Zp = zmod`.
`ZqRounding.eca` drops its matching `type Zp <= zmod` override. In this
formalization both types are later instantiated with the integers modulo q, so
we do not expect the final theorem to have used the unsound behaviour, but we
have not proved that.

```diff
@@ -64,11 +64,11 @@
 
 hint exact : idI.
 
-type polyXnD1.
+(* polyXnD1 is RingQuotientDflInv's qT, renamed in the clone below. *)
 
 clone include RingQuotientDflInv with
-  type qT <- polyXnD1,
   op p <- I
+  rename "qT" as "polyXnD1" rename "piK" as "piK'"
 
   proof IdealAxioms.*.
 
@@ -540,14 +540,14 @@
 
 abstract theory PolyReduceZp.
 
-type Zp.
+(* Zp is ZModRing's zmod: see the definition after the clone below. *)
 
 op p : { int | 2 <= p } as ge2_p.
 
 clone import ZModRing as Zp with
-    type  zmod  <= Zp,
     op    p     <= p
     proof ge2_p by exact/ge2_p.
+type Zp = zmod.
 
 clone include PolyReduce with
     type BasePoly.coeff        <- Zp,
@@ -1304,7 +1304,7 @@
 axiom gt0_n : 0 < n.
 
 clone import PolyReduceZp as PolyReduceZq with
-  type Zp <= zmod,
+  (* Zp is zmod in PolyReduceZp: no override. *)
   op p <= q,
   op n <= n,
   theory Zp <= ZModQ
```

## `Dilithium.ec`

Four proof steps change, all inside the agent's scratchpad. In r2026.10
`byehoare` and `bypr` also ask for the bound to be non-negative; each new goal
is closed from existing lemmas. No statement changes, no lemma is added, and
the file still has no `admit`.

```diff
@@ -1410,7 +1410,7 @@
   rewrite /state_potential /programmed_inv hskarg FMap.fsize_empty /= qS_ge0.
   apply Xreal.xle_cxr_l.
   move: harg => /= [hpk hsk']; rewrite hsk' /= /external_budget; smt(qS_ge0 qH_ge0).
-  by [].
+  by []. by apply trial_cost_ge0; [exact ge0_pmax | exact qS_ge0 | trivial].
 qed.
 
 local module MonitoredGame (B : SD.FSaG.DSS.Adv_EFCMA_RO) (Policy : ROMCollisionPolicy) = {
@@ -2283,7 +2283,7 @@
   - by rnd.
   - by rnd; auto => />; rewrite pred1E.
   - call (_ : (glob G)=(glob G){m} /\ arg=ks0 ==> res) => //.
-    rewrite /pr; bypr => /> &0 eqGlob.
+    rewrite /pr; bypr => /> &0; rewrite Pr[mu_ge0] /= => eqGlob _.
     by byequiv (_ : ={glob G,arg} ==> ={res,glob G}) => //; proc true.
   by hoare; call (_ : true); auto => /#.
 qed.
@@ -3094,7 +3094,7 @@
   split; first by rewrite /b2r; smt().
   move=> _; exact (hidden_collision_indicator ws result).
   by [].
-  move=> &hr; apply Xreal.xle_cxr_r; move=> hdom; exact (hdom res{hr}).
+  move=> &hr; apply Xreal.xle_cxr_r; move=> hdom; exact (hdom res{hr}). by apply mulr_ge0; [smt() | exact log_hit_cost_ge0].
 qed.
 
 module SequentialRawTranscript = {
@@ -4082,7 +4082,7 @@
 lemma check_batch_bound sk0 : SD.check sk0 =>
   phoare [CheckBatch.run : sk=sk0 /\ size ws<=external_budget ==> res] <= (hidden_budget sk0).
 proof.
-  move=> hsk; bypr=> &m [hkey hsize].
+  move=> hsk; bypr=> &m; split; [apply (ler_trans Pr[FailedBatch.run(sk0,qS) @ &m : hidden_collision [] res]); [by rewrite Pr[mu_ge0] | by apply (failed_batch_budget sk0 [] &m hsk); smt(qS_ge0 qH_ge0)] | move=> [hkey hsize]].
   rewrite hkey (check_batch_probability sk0 ws{m} &m).
   exact (failed_batch_budget sk0 ws{m} &m hsk hsize).
 qed.
```

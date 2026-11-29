(* Read-only expressions and P9. Build after ReleaseFacts.v. *)
From Coq Require Import List Bool.
Require Import ReleaseFacts.
Import ListNotations.

Section Expressions.
  Context {Name Value Label : Type}.
  Variable truth : Value -> bool.
  Definition Inputs := Name -> Label * option Value.

  Inductive Expr :=
  | Literal (v : Value)
  | Input (x : Name)
  | Binary (op : Value -> Value -> option Value) (lhs rhs : Expr)
  | Choose (guard yes no : Expr).

  (* In a boolean language, x && y is Choose x y (Literal false), and
     x || y is Choose x (Literal true) y. Binary evaluates left to right. *)
  Record Answer := { value : option Value; reads : list Name; clear : bool }.
  Definition pure (v : option Value) := {| value := v; reads := []; clear := true |}.

  Definition bind_read (r : Answer) (next : Value -> Answer) : Answer :=
    match value r with
    | None => r
    | Some v =>
        let s := next v in
        {| value := value s; reads := reads r ++ reads s; clear := clear r && clear s |}
    end.

  Fixpoint eval (visible : Label -> bool) (w : Inputs) (e : Expr) : Answer :=
    match e with
    | Literal v => pure (Some v)
    | Input x => {| value := snd (w x); reads := [x]; clear := visible (fst (w x)) |}
    | Binary op lhs rhs =>
        bind_read (eval visible w lhs) (fun x =>
        bind_read (eval visible w rhs) (fun y => pure (op x y)))
    | Choose guard yes no =>
        bind_read (eval visible w guard) (fun v =>
          if truth v then eval visible w yes else eval visible w no)
    end.

  Definition footprint (visible : Label -> bool) (w : Inputs) (r : Answer) :=
    clear r = forallb (fun x => visible (fst (w x))) (reads r).

  Lemma bind_footprint visible w r f :
    footprint visible w r -> (forall x, footprint visible w (f x)) ->
    footprint visible w (bind_read r f).
  Proof.
    destruct r as [[v|] xs b]; unfold footprint; simpl; intros Hr Hf.
    - now rewrite forallb_app, <- Hr, <- (Hf v).
    - exact Hr.
  Qed.

  Theorem exact_read_label visible w e : footprint visible w (eval visible w e).
  Proof.
    induction e as [v|x|op lhs IHl rhs IHr|g IHg yes IHy no IHn]; simpl.
    - reflexivity.
    - unfold footprint; simpl. now rewrite andb_true_r.
    - apply bind_footprint; [exact IHl|]. intro x.
      apply bind_footprint; [exact IHr|]. reflexivity.
    - apply bind_footprint; [exact IHg|]. intro x. now destruct (truth x).
  Qed.

  Definition cell_view (visible : Label -> bool) (c : Label * option Value) :=
    if visible (fst c) then Some c else None.
  Definition agrees visible (w1 w2 : Inputs) :=
    forall x, cell_view visible (w1 x) = cell_view visible (w2 x).

  Definition related (r s : Answer) :=
    clear r = clear s /\ (clear r = true -> r = s).

  Lemma opaque_bind r f : clear r = false -> clear (bind_read r f) = false.
  Proof. destruct r as [[v|] xs b]; simpl; intros ->; reflexivity. Qed.

  Lemma clear_bind r f : clear r = true -> (forall v, clear (f v) = true) ->
    clear (bind_read r f) = true.
  Proof. destruct r as [[v|] xs b]; simpl; intros -> H; [apply H|reflexivity]. Qed.

  Lemma bind_related r s f g :
    related r s -> (forall x, related (f x) (g x)) ->
    related (bind_read r f) (bind_read s g).
  Proof.
    intros [Hflag Heq] Hnext. destruct (clear r) eqn:Hclear.
    - specialize (Heq eq_refl). subst s.
      destruct r as [[v|] xs b]; simpl in Hclear; subst b.
      + destruct (Hnext v) as [Hflag' Heq']. split; simpl.
        * exact Hflag'.
        * intro H. unfold bind_read; simpl. now rewrite (Heq' H).
      + split; auto.
    - unfold related. rewrite (opaque_bind r f Hclear), (opaque_bind s g (eq_sym Hflag)).
      split; congruence.
  Qed.

  Theorem expression_agreement visible w1 w2 (H : agrees visible w1 w2) e :
    related (eval visible w1 e) (eval visible w2 e).
  Proof.
    induction e as [v|x|op lhs IHl rhs IHr|g IHg yes IHy no IHn]; simpl.
    - split; auto.
    - specialize (H x). unfold cell_view in H. unfold related; simpl.
      destruct (w1 x) as [l a], (w2 x) as [m b]; simpl in *.
      destruct (visible l), (visible m); try discriminate H.
      + inversion H; subst. split; auto.
      + split; congruence.
    - apply bind_related; [exact IHl|]. intro x.
      apply bind_related; [exact IHr|]. intro y. split; auto.
    - apply bind_related; [exact IHg|]. intro x. now destruct (truth x).
  Qed.

  (* Different members of a coalition may read the individual inputs
     while none can read their join. Only the forward
     implication from visibility of a join to visibility of its inputs is used. *)
  Section JoinedLabels.
    Variables (unit : Label) (join : Label -> Label -> Label) (visible : Label -> bool).
    Hypothesis visible_parts : forall a b, visible (join a b) = true ->
      visible a = true /\ visible b = true.

    Fixpoint joined (w : Inputs) (xs : list Name) :=
      match xs with [] => unit | x :: tail => join (fst (w x)) (joined w tail) end.

    Lemma joined_requires_reads w xs : visible (joined w xs) = true ->
      forallb (fun x => visible (fst (w x))) xs = true.
    Proof.
      induction xs as [|x tail IH]; simpl; auto. intro H.
      apply visible_parts in H as [Hx Htail]. now rewrite Hx, (IH Htail).
    Qed.

    Lemma joined_equal w1 w2 (H : agrees visible w1 w2) xs :
      forallb (fun x => visible (fst (w1 x))) xs = true -> joined w1 xs = joined w2 xs.
    Proof.
      induction xs as [|x tail IH]; simpl; auto. intro Hall.
      apply andb_true_iff in Hall as [Hx Htail]. rewrite (IH Htail).
      specialize (H x). unfold cell_view in H. rewrite Hx in H.
      destruct (visible (fst (w2 x))); inversion H. reflexivity.
    Qed.

    Theorem joined_expression_agreement w1 w2 (H : agrees visible w1 w2) e :
      let r1 := eval visible w1 e in let r2 := eval visible w2 e in
      let l1 := joined w1 (reads r1) in let l2 := joined w2 (reads r2) in
      visible l1 = visible l2 /\
      (visible l1 = true -> (value r1, reads r1, l1) = (value r2, reads r2, l2)).
    Proof.
      cbn zeta. pose proof (expression_agreement visible w1 w2 H e) as [Hbit Hsame].
      pose proof (exact_read_label visible w1 e) as E1. unfold footprint in E1.
      pose proof (exact_read_label visible w2 e) as E2. unfold footprint in E2.
      destruct (clear (eval visible w1 e)) eqn:Hclear.
      - specialize (Hsame eq_refl). rewrite <- Hsame.
        rewrite (joined_equal _ _ H _ (eq_sym E1)). auto.
      - assert (opaque : forall w xs, forallb (fun x => visible (fst (w x))) xs = false ->
                   visible (joined w xs) = false).
        { intros w xs Hno. destruct (visible (joined w xs)) eqn:Hv; auto.
          pose proof (joined_requires_reads _ _ Hv). congruence. }
        rewrite (opaque _ _ (eq_sym E1)), (opaque w2 _ (eq_sym (eq_trans Hbit E2))).
        split; congruence.
    Qed.
  End JoinedLabels.

  (* A confidentiality or integrity projection may expose strictly more
     than a public, trusted input. Hidden input labels can vary by world. *)
  Lemma restrict_agreement (fine coarse : Label -> bool) w1 w2 :
    (forall l, fine l = true -> coarse l = true) ->
    agrees coarse w1 w2 -> agrees fine w1 w2.
  Proof.
    intros inclusion H x. specialize (H x). unfold cell_view in *.
    destruct (w1 x) as [l a], (w2 x) as [m b]; simpl in *.
    destruct (coarse l) eqn:Hl, (coarse m) eqn:Hm; try discriminate H.
    - now inversion H; subst.
    - destruct (fine l) eqn:Fl, (fine m) eqn:Fm; auto;
        first [pose proof (inclusion l Fl); congruence | pose proof (inclusion m Fm); congruence].
  Qed.
End Expressions.

Inductive ErrorRule := EvaluatedReads | StatementHeader.

Section Statements.
  Context {Name Value Label Site : Type}.
  Variable truth : Value -> bool.
  Variable public_trusted : Label -> bool.
  Variable rule : ErrorRule.
  Local Notation E := (@Expr Name Value).
  Local Notation W := (@Inputs Name Value Label).
  Local Notation R := (@Answer Name Value).
  Local Notation S := (@Stmt E Site).
  Local Notation T := (list (@Step Site bool)).

  (* The reference interpreter also inspects the names in the statement's
     own expression when deciding a fatal error. A branch body is separate. *)
  Fixpoint header (w : W) (e : E) : bool :=
    match e with
    | Literal _ => true
    | Input x => public_trusted (fst (w x))
    | Binary _ lhs rhs => header w lhs && header w rhs
    | Choose g yes no => header w g && header w yes && header w no
    end.
  Definition header_ok (w : W) (e : E) :=
    match rule with EvaluatedReads => true | StatementHeader => header w e end.

  Theorem header_covers_reads w e : header w e = true -> clear (eval truth public_trusted w e) = true.
  Proof.
    induction e as [v|x|op lhs IHl rhs IHr|g IHg yes IHy no IHn]; simpl; intro H.
    - reflexivity.
    - exact H.
    - apply andb_true_iff in H as [Hl Hr]. apply clear_bind; [auto|]. intro x.
      apply clear_bind; [auto|reflexivity].
    - apply andb_true_iff in H as [Hgy Hn]. apply andb_true_iff in Hgy as [Hg Hy].
      apply clear_bind; [auto|]. intro x. destruct (truth x); auto.
  Qed.

  Lemma header_agreement w1 w2 (H : agrees public_trusted w1 w2) e :
    header_ok w1 e = header_ok w2 e.
  Proof.
    unfold header_ok. destruct rule; [reflexivity|].
    induction e as [v|x|op lhs IHl rhs IHr|g IHg yes IHy no IHn]; simpl.
    - reflexivity.
    - exact (proj1 (expression_agreement truth public_trusted w1 w2 H (Input x))).
    - now rewrite IHl, IHr.
    - now rewrite IHg, IHy, IHn.
  Qed.

  Definition failed (v : option Value) := match v with None => true | Some _ => false end.
  Definition checkpoint (loc : Site) (pc h : bool) (r : R) : @Step Site bool :=
    let eligible := pc && clear r && h in
    {| site := loc; witness := if eligible then Some (failed (value r)) else None;
       fatal := eligible && failed (value r) |}.

  Definition seq_trace (xs ys : T) :=
    match first_fatal xs with Some _ => xs | None => xs ++ ys end.

  Lemma first_fatal_seq (xs ys : T) : first_fatal (seq_trace xs ys) =
    match first_fatal xs with Some loc => Some loc | None => first_fatal ys end.
  Proof.
    assert (Happ : first_fatal (xs ++ ys) =
      match first_fatal xs with Some loc => Some loc | None => first_fatal ys end).
    { induction xs as [|step tail IH]; simpl; auto. now destruct (fatal step). }
    unfold seq_trace. destruct (first_fatal xs) eqn:Hx; assumption.
  Qed.

  Fixpoint trace (w : W) (pc : bool) (s : S) : T :=
    match s with
    | Check loc e =>
        [checkpoint loc pc (header_ok w e) (eval truth public_trusted w e)]
    | Seq a b => seq_trace (trace w pc a) (trace w pc b)
    | Branch loc e yes no =>
        let r := eval truth public_trusted w e in
        checkpoint loc pc (header_ok w e) r ::
        match value r with
        | None => []
        | Some v => if truth v then trace w (pc && clear r) yes else trace w (pc && clear r) no
        end
    end.

  Lemma checkpoint_certified loc pc h r : certified (fun b => b) (checkpoint loc pc h r).
  Proof. unfold certified, checkpoint; simpl. now destruct (pc && clear r && h). Qed.

  Lemma trace_certified w s : forall pc, Forall (certified (fun b => b)) (trace w pc s).
  Proof.
    induction s as [loc e|a IHa b IHb|loc e yes IHy no IHn]; intro pc; simpl.
    - constructor; [apply checkpoint_certified|constructor].
    - unfold seq_trace. destruct (first_fatal (trace w pc a)); auto.
      apply Forall_app. auto.
    - constructor; [apply checkpoint_certified|].
      destruct (value (eval truth public_trusted w e)) as [v|]; [destruct (truth v); auto|constructor].
  Qed.

  Lemma decisions_append (xs ys : T) : decisions (xs ++ ys) = decisions xs ++ decisions ys.
  Proof.
    induction xs as [|s xs IH]; simpl; auto. destruct (witness s); simpl; now rewrite IH.
  Qed.

  Lemma opaque_trace w s : decisions (trace w false s) = [].
  Proof.
    induction s as [loc e|a IHa b IHb|loc e yes IHy no IHn]; simpl.
    - reflexivity.
    - unfold seq_trace. destruct (first_fatal (trace w false a)); auto.
      now rewrite decisions_append, IHa, IHb.
    - destruct (value (eval truth public_trusted w e)) as [v|]; [destruct (truth v); auto|reflexivity].
  Qed.

  Lemma checkpoint_agreement loc pc h (r s : R) (xs ys : T) :
    related r s -> decisions xs = decisions ys ->
    decisions (checkpoint loc pc h r :: xs) = decisions (checkpoint loc pc h s :: ys).
  Proof.
    intros [Hflag Heq] Htail. destruct (clear r) eqn:Hr.
    - specialize (Heq eq_refl). subst s. simpl. rewrite Htail. reflexivity.
    - simpl. rewrite Hr, <- Hflag. destruct pc; exact Htail.
  Qed.

  Theorem projected_decisions_agree w1 w2 (H : agrees public_trusted w1 w2) s :
    decisions (trace w1 true s) = decisions (trace w2 true s).
  Proof.
    induction s as [loc e|a IHa b IHb|loc e yes IHy no IHn]; cbn [trace].
    - rewrite (header_agreement w1 w2 H e).
      apply checkpoint_agreement; [apply expression_agreement; exact H|reflexivity].
    - pose proof (aligned_failure_site (fun b => b) _ _
          (trace_certified w1 a true) (trace_certified w2 a true) IHa) as Hstop.
      unfold seq_trace. rewrite Hstop. destruct (first_fatal (trace w2 true a)); auto.
      now rewrite !decisions_append, IHa, IHb.
    - pose proof (expression_agreement truth public_trusted w1 w2 H e) as Hexpr.
      rewrite (header_agreement w1 w2 H e). apply checkpoint_agreement; [exact Hexpr|].
      remember (eval truth public_trusted w1 e) as r1.
      remember (eval truth public_trusted w2 e) as r2.
      destruct Hexpr as [Hflag Heq]. destruct (clear r1) eqn:Hr.
      + rewrite <- (Heq eq_refl), Hr.
        destruct (value r1) as [v|]; [destruct (truth v); auto|reflexivity].
      + rewrite <- Hflag. simpl.
        destruct (value r1) as [v|], (value r2) as [u|];
          try destruct (truth v); try destruct (truth u); now rewrite ?opaque_trace.
  Qed.

  (* Instantiate visible with observer-readability or with trust. This
     implication is the only inclusion required of that label projection. *)
  Theorem expression_failure_site (visible : Label -> bool) w1 w2 s :
    (forall l, public_trusted l = true -> visible l = true) ->
    agrees visible w1 w2 -> first_fatal (trace w1 true s) = first_fatal (trace w2 true s).
  Proof.
    intros Hsub Hworld. apply (aligned_failure_site (fun b => b));
      try apply trace_certified.
    apply projected_decisions_agree. exact (restrict_agreement _ _ _ _ Hsub Hworld).
  Qed.
End Statements.

Section PairProjections.
  Context {Name Value Label Site : Type}.
  Variables (truth : Value -> bool) (public trusted : Label -> bool).
  Variable rule : ErrorRule.
  Variables (w1 w2 : @Inputs Name Value Label) (s : @Stmt (@Expr Name Value) Site).
  Local Notation pt := (fun l => public l && trusted l).
  Local Notation stop w := (first_fatal (trace truth pt rule w true s)).

  Corollary confidentiality_failure_site (readable : Label -> bool) :
    (forall l, public l = true -> readable l = true) ->
    agrees readable w1 w2 -> stop w1 = stop w2.
  Proof.
    intros Hpub Hpair. apply (expression_failure_site truth pt rule readable); auto.
    intros l H. apply andb_true_iff in H as [Hp _]. now apply Hpub.
  Qed.

  Corollary integrity_failure_site : agrees trusted w1 w2 -> stop w1 = stop w2.
  Proof.
    intro Hpair. apply (expression_failure_site truth pt rule trusted); auto.
    intros l H. now apply andb_true_iff in H as [_ Ht].
  Qed.
End PairProjections.

Section SingleInput.
  Context {Name Site : Type}.
  Variable flag : Name -> bool.
  Variable w : Name -> option bool.
  Definition labelled (x : Name) := (flag x, w x).

  Fixpoint lift_inputs (s : @Stmt Name Site) : @Stmt (@Expr Name bool) Site :=
    match s with
    | Check loc x => Check loc (Input x)
    | Seq a b => Seq (lift_inputs a) (lift_inputs b)
    | Branch loc x yes no => Branch loc (Input x) (lift_inputs yes) (lift_inputs no)
    end.

  Theorem single_input_conservative rule s : forall pc,
    first_fatal (trace (fun b => b) (fun b => b) rule labelled pc (lift_inputs s)) = execute flag w pc s.
  Proof.
    induction s as [loc x|a IHa b IHb|loc x yes IHy no IHn]; intro pc.
    - cbn [lift_inputs trace first_fatal execute]. unfold checkpoint, header_ok, labelled.
      destruct rule; cbn; destruct pc, (flag x), (w x); reflexivity.
    - cbn [lift_inputs trace execute]. now rewrite first_fatal_seq, IHa, IHb.
    - cbn [lift_inputs trace first_fatal execute]. unfold checkpoint, header_ok.
      destruct rule; cbn [header eval labelled fst snd clear value fatal];
        change (fst (labelled x)) with (flag x) in *;
        change (snd (labelled x)) with (w x) in *;
        destruct pc, (flag x), (w x) as [[|]|]; cbn; auto.
  Qed.
End SingleInput.

Module BoundaryExamples.
  Definition inputs (x : nat) : bool * option bool :=
    match x with
    | 0 => (true, Some false)
    | 1 => (false, Some true)
    | 2 => (true, None)
    | _ => (true, Some true)
    end.
  Definition inspect := eval (fun b => b) (fun b => b) inputs.
  Definition require_equal (a b : bool) := if Bool.eqb a b then Some a else None.

  Example short_and : inspect (Choose (Input 0) (Input 1) (Literal false)) =
    {| value := Some false; reads := [0]; clear := true |}.
  Proof. reflexivity. Qed.

  Example short_or : inspect (Choose (Input 3) (Literal true) (Input 2)) =
    {| value := Some true; reads := [3]; clear := true |}.
  Proof. reflexivity. Qed.

  Example left_failure : inspect (Binary require_equal (Input 2) (Input 1)) =
    {| value := None; reads := [2]; clear := true |}.
  Proof. reflexivity. Qed.

  Example right_failure : inspect (Binary require_equal (Input 1) (Input 2)) =
    {| value := None; reads := [1; 2]; clear := false |}.
  Proof. reflexivity. Qed.

  Example operator_failure : inspect (Binary require_equal (Input 0) (Input 3)) =
    {| value := None; reads := [0; 3]; clear := true |}.
  Proof. reflexivity. Qed.

  Example guarded_failure : inspect (Choose (Input 1) (Input 2) (Literal false)) =
    {| value := None; reads := [1; 2]; clear := false |}.
  Proof. reflexivity. Qed.

  Example guard_failure : inspect (Choose (Input 2) (Input 1) (Input 3)) =
    {| value := None; reads := [2]; clear := true |}.
  Proof. reflexivity. Qed.

  (* The public guard selects a missing public input. The sensitive input
     in the other arm contributes only to the whole-header fatality rule. *)
  Definition two_checks : @Stmt (@Expr nat bool) nat :=
    Seq (Check 7 (Choose (Input 0) (Input 1) (Input 2))) (Check 8 (Input 2)).
  Example header_changes_first_site :
    first_fatal (trace (fun b => b) (fun b => b) EvaluatedReads inputs true two_checks) = Some 7 /\
    first_fatal (trace (fun b => b) (fun b => b) StatementHeader inputs true two_checks) = Some 8.
  Proof. split; reflexivity. Qed.
End BoundaryExamples.

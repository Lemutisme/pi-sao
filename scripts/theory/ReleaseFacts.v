(* Trace and filter proof obligations of robust release, for arbitrary finite lists.
   Check with Coq 8.20: coqc ReleaseFacts.v; coqchk ReleaseFacts. *)
From Coq Require Import List.
Import ListNotations.

Section FilterContract.
  Context {Row : Type}.
  Variable inserted : Row -> Prop.

  (* An extensional order contract: old rows, including duplicates, remain
     in order; each extra row has the specified origin. *)
  Inductive extends : list Row -> list Row -> Prop :=
  | end_rows : extends [] []
  | keep_row x xs ys : extends xs ys -> extends (x :: xs) (x :: ys)
  | add_row x xs ys : inserted x -> extends xs ys -> extends xs (x :: ys).

  Variables matches trusted : Row -> bool.

  Theorem trusted_filter_alignment original extended :
    (forall x, inserted x -> trusted x = false) ->
    extends original extended ->
    filter trusted (filter matches original) =
    filter trusted (filter matches extended).
  Proof.
    intros Huntrusted Hext.
    induction Hext as [|x xs ys Hext IH|x xs ys Hadded Hext IH].
    - reflexivity.
    - simpl. destruct (matches x); simpl; rewrite IH; reflexivity.
    - simpl. destruct (matches x); simpl.
      + rewrite (Huntrusted x Hadded). exact IH.
      + exact IH.
  Qed.
End FilterContract.

Section FatalSites.
  Context {Site Inputs : Type}.
  Variable raises : Inputs -> bool.

  (* A Some witness contains the public, trusted inputs needed to decide
     this step's fatal error. The caller chooses the observation of a site. *)
  Record Step := { site : Site; witness : option Inputs; fatal : bool }.
  Definition certified (s : Step) :=
    fatal s = match witness s with Some x => raises x | None => false end.

  Fixpoint decisions (trace : list Step) : list (Site * Inputs) :=
    match trace with
    | [] => []
    | s :: tail => match witness s with
                   | Some x => (site s, x) :: decisions tail
                   | None => decisions tail
                   end
    end.

  Fixpoint first_fatal (trace : list Step) : option Site :=
    match trace with
    | [] => None
    | s :: tail => if fatal s then Some (site s) else first_fatal tail
    end.

  Fixpoint first_raising_decision (ds : list (Site * Inputs)) : option Site :=
    match ds with
    | [] => None
    | (loc, x) :: tail => if raises x then Some loc else first_raising_decision tail
    end.

  Lemma locate_in_projection trace :
    Forall certified trace ->
    first_fatal trace = first_raising_decision (decisions trace).
  Proof.
    intro H. induction H as [|s tail Hstep Htail IH].
    - reflexivity.
    - simpl. unfold certified in Hstep. rewrite Hstep.
      destruct (witness s) as [x|]; simpl; [destruct (raises x)|]; auto.
  Qed.

  Theorem aligned_failure_site left right :
    Forall certified left -> Forall certified right ->
    decisions left = decisions right -> first_fatal left = first_fatal right.
  Proof.
    intros Hl Hr Hdec.
    now rewrite (locate_in_projection left Hl), (locate_in_projection right Hr), Hdec.
  Qed.
End FatalSites.

(* A read-only fragment of P9. One guard or check reads one immutable
   input. A missing input raises an error. A sensitive error skips the
   statement, so an enclosing sequence can continue at its original pc. *)
Section BranchingErrors.
  Context {Name Site : Type}.
  Variable public_trusted : Name -> bool.
  Definition World := Name -> option bool.

  Inductive Stmt :=
  | Check (at_site : Site) (x : Name)
  | Seq (first rest : Stmt)
  | Branch (at_site : Site) (x : Name) (yes no : Stmt).

  (* None is normal completion; Some carries the first fatal source site. *)
  Fixpoint execute (w : World) (clear_pc : bool) (s : Stmt) : option Site :=
    match s with
    | Check loc x =>
        match w x with
        | Some _ => None
        | None => if andb clear_pc (public_trusted x) then Some loc else None
        end
    | Seq first rest =>
        match execute w clear_pc first with
        | Some loc => Some loc
        | None => execute w clear_pc rest
        end
    | Branch loc x yes no =>
        let clear := andb clear_pc (public_trusted x) in
        match w x with
        | Some true => execute w clear yes
        | Some false => execute w clear no
        | None => if clear then Some loc else None
        end
    end.

  Lemma opaque_context_completes (w : World) s : execute w false s = None.
  Proof.
    induction s as [loc x|first IHfirst rest IHrest|loc x yes IHyes no IHno]; simpl.
    - now destruct (w x).
    - now rewrite IHfirst.
    - destruct (w x) as [[|]|]; auto.
  Qed.

  Theorem branching_error_site (left right : World)
    (agree : forall x, public_trusted x = true -> left x = right x) s :
    execute left true s = execute right true s.
  Proof.
    induction s as [loc x|first IHfirst rest IHrest|loc x yes IHyes no IHno]; simpl.
    - destruct (public_trusted x) eqn:Hx.
      + now rewrite (agree x Hx).
      + now destruct (left x), (right x).
    - now rewrite IHfirst, IHrest.
    - destruct (public_trusted x) eqn:Hx.
      + rewrite (agree x Hx). destruct (right x) as [[|]|]; auto.
      + destruct (left x) as [[|]|], (right x) as [[|]|];
          repeat rewrite opaque_context_completes; reflexivity.
  Qed.
End BranchingErrors.

Section ObserverView.
  Context {Event : Type}.

  (* A fixed observer sees the arguments and effects of an event. The proof
     classifies each visible event as transparent or a declassification.
     These classifications can differ even when the visible payloads agree. *)
  Record Release := { transparent : list Event; declassified : list Event }.
  Definition ordered_view (r : Release) := transparent r ++ declassified r.

  (* Lemma 4 supplies ordered_view for each run. Lemmas 0 and 1 give
     transparent equality horizontally; Lemma 5 gives suffix equality
     vertically. No fixed split position across all four runs is assumed. *)
  Theorem four_view_composition clean1 clean2 added1 added2 :
    transparent clean1 = transparent clean2 ->
    transparent added1 = transparent added2 ->
    declassified clean1 = declassified added1 ->
    declassified clean2 = declassified added2 ->
    ordered_view clean1 = ordered_view clean2 ->
    ordered_view added1 = ordered_view added2.
  Proof.
    intros Hclean Hadded Hleft Hright Hview.
    unfold ordered_view in *.
    rewrite Hclean in Hview.
    apply app_inv_head in Hview.
    now rewrite Hadded, <- Hleft, <- Hright, Hview.
  Qed.
End ObserverView.

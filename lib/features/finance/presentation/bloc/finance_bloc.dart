import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../../../core/utils/action_notice.dart';
import '../../data/models/finance_models.dart';
import '../../data/repositories/finance_repository.dart';

abstract class FinanceEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class LoadFinanceSummary extends FinanceEvent {}

class CalculateSellingPriceEvent extends FinanceEvent {
  final double ingredientsCost;
  final double packagingCost;
  final double utilitiesCost;
  final double desiredMargin;

  CalculateSellingPriceEvent({
    required this.ingredientsCost,
    this.packagingCost = 0.0,
    this.utilitiesCost = 0.0,
    this.desiredMargin = 40.0,
  });

  @override
  List<Object?> get props => [ingredientsCost, packagingCost, utilitiesCost, desiredMargin];
}

class AddExpenseEvent extends FinanceEvent {
  final String title;
  final String category;
  final double amount;
  final String? notes;

  AddExpenseEvent({required this.title, required this.category, required this.amount, this.notes});

  @override
  List<Object?> get props => [title, category, amount, notes];
}

abstract class FinanceState extends Equatable {
  @override
  List<Object?> get props => [];
}

class FinanceInitial extends FinanceState {}
class FinanceLoading extends FinanceState {}

class FinanceLoaded extends FinanceState {
  final FinanceSummary summary;
  final PricingResult? pricingResult;
  final List<ExpenseModel> expenses;
  final ActionNotice? notice;

  FinanceLoaded({
    required this.summary,
    this.pricingResult,
    this.expenses = const [],
    this.notice,
  });

  FinanceLoaded copyWith({
    FinanceSummary? summary,
    PricingResult? pricingResult,
    List<ExpenseModel>? expenses,
    ActionNotice? notice,
  }) {
    return FinanceLoaded(
      summary: summary ?? this.summary,
      pricingResult: pricingResult ?? this.pricingResult,
      expenses: expenses ?? this.expenses,
      notice: notice ?? this.notice,
    );
  }

  @override
  List<Object?> get props => [summary, pricingResult, expenses, notice];
}

class FinanceError extends FinanceState {
  final String message;
  FinanceError({required this.message});

  @override
  List<Object?> get props => [message];
}

class FinanceBloc extends Bloc<FinanceEvent, FinanceState> {
  final FinanceRepository repository;

  FinanceBloc({required this.repository}) : super(FinanceInitial()) {
    on<LoadFinanceSummary>((event, emit) async {
      emit(FinanceLoading());
      try {
        final summary = await repository.getSummary();
        final expenses = await repository.getExpenses();
        emit(FinanceLoaded(summary: summary, expenses: expenses));
      } catch (e) {
        emit(FinanceError(message: e.toString()));
      }
    });

    on<AddExpenseEvent>((event, emit) async {
      try {
        await repository.addExpense(
          title: event.title,
          category: event.category,
          amount: event.amount,
          notes: event.notes,
        );
        final summary = await repository.getSummary();
        final expenses = await repository.getExpenses();
        emit(FinanceLoaded(
          summary: summary,
          expenses: expenses,
          notice: ActionNotice.success('${event.title} (${event.amount.toStringAsFixed(0)}) recorded.'),
        ));
      } catch (e) {
        final current = state;
        if (current is FinanceLoaded) emit(current.copyWith(notice: ActionNotice.failure(e)));
      }
    });

    on<CalculateSellingPriceEvent>((event, emit) async {
      try {
        final result = await repository.calculatePrice(
          ingredientsCost: event.ingredientsCost,
          packagingCost: event.packagingCost,
          utilitiesCost: event.utilitiesCost,
          desiredMargin: event.desiredMargin,
        );
        if (state is FinanceLoaded) {
          emit((state as FinanceLoaded).copyWith(pricingResult: result));
        }
      } catch (e) {
        // error handled
      }
    });
  }
}

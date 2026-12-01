import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../../../core/utils/action_notice.dart';
import '../../data/models/inventory_models.dart';
import '../../data/repositories/inventory_repository.dart';

abstract class InventoryEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class LoadInventory extends InventoryEvent {
  final bool lowStockOnly;
  LoadInventory({this.lowStockOnly = false});

  @override
  List<Object?> get props => [lowStockOnly];
}

class GenerateShoppingListEvent extends InventoryEvent {}

class AddInventoryItem extends InventoryEvent {
  final String name;
  final String unit;
  final double quantity;
  final double costPerUnit;
  final double lowStockThreshold;

  AddInventoryItem({
    required this.name,
    required this.unit,
    required this.quantity,
    required this.costPerUnit,
    required this.lowStockThreshold,
  });

  @override
  List<Object?> get props => [name, unit, quantity, costPerUnit, lowStockThreshold];
}

/// Adds purchased stock to an existing item.
class RestockInventoryItem extends InventoryEvent {
  final InventoryItemModel item;
  final double quantity;

  RestockInventoryItem({required this.item, required this.quantity});

  @override
  List<Object?> get props => [item.id, quantity];
}

abstract class InventoryState extends Equatable {
  @override
  List<Object?> get props => [];
}

class InventoryInitial extends InventoryState {}
class InventoryLoading extends InventoryState {}

class InventoryLoaded extends InventoryState {
  final List<InventoryItemModel> items;
  final ShoppingListModel? shoppingList;
  final bool isGeneratingShoppingList;
  final ActionNotice? notice;

  InventoryLoaded({
    required this.items,
    this.shoppingList,
    this.isGeneratingShoppingList = false,
    this.notice,
  });

  InventoryLoaded copyWith({
    List<InventoryItemModel>? items,
    ShoppingListModel? shoppingList,
    bool? isGeneratingShoppingList,
    ActionNotice? notice,
  }) {
    return InventoryLoaded(
      items: items ?? this.items,
      shoppingList: shoppingList ?? this.shoppingList,
      isGeneratingShoppingList: isGeneratingShoppingList ?? this.isGeneratingShoppingList,
      notice: notice ?? this.notice,
    );
  }

  @override
  List<Object?> get props => [items, shoppingList, isGeneratingShoppingList, notice];
}

class InventoryError extends InventoryState {
  final String message;
  InventoryError({required this.message});

  @override
  List<Object?> get props => [message];
}

class InventoryBloc extends Bloc<InventoryEvent, InventoryState> {
  final InventoryRepository repository;

  InventoryBloc({required this.repository}) : super(InventoryInitial()) {
    on<LoadInventory>((event, emit) async {
      emit(InventoryLoading());
      try {
        final items = await repository.getInventory(lowStockOnly: event.lowStockOnly);
        emit(InventoryLoaded(items: items));
      } catch (e) {
        emit(InventoryError(message: e.toString()));
      }
    });

    on<AddInventoryItem>((event, emit) async {
      try {
        await repository.addInventoryItem(
          name: event.name,
          unit: event.unit,
          quantity: event.quantity,
          costPerUnit: event.costPerUnit,
          lowStockThreshold: event.lowStockThreshold,
        );
        final items = await repository.getInventory();
        emit(InventoryLoaded(items: items, notice: ActionNotice.success('${event.name} added to your inventory.')));
      } catch (e) {
        _emitFailure(emit, e);
      }
    });

    on<RestockInventoryItem>((event, emit) async {
      try {
        await repository.adjustStock(itemId: event.item.id, movementType: 'PURCHASE', quantity: event.quantity);
        final items = await repository.getInventory();
        emit(InventoryLoaded(
          items: items,
          notice: ActionNotice.success('Added ${_fmt(event.quantity)} ${event.item.unit} to ${event.item.name}.'),
        ));
      } catch (e) {
        _emitFailure(emit, e);
      }
    });

    on<GenerateShoppingListEvent>((event, emit) async {
      if (state is InventoryLoaded) {
        emit((state as InventoryLoaded).copyWith(isGeneratingShoppingList: true));
      }
      try {
        final list = await repository.generateShoppingList();
        if (state is InventoryLoaded) {
          emit((state as InventoryLoaded).copyWith(
            shoppingList: list,
            isGeneratingShoppingList: false,
          ));
        }
      } catch (e) {
        if (state is InventoryLoaded) {
          emit((state as InventoryLoaded).copyWith(isGeneratingShoppingList: false));
        }
      }
    });
  }

  void _emitFailure(Emitter<InventoryState> emit, Object error) {
    final current = state;
    if (current is InventoryLoaded) {
      emit(current.copyWith(notice: ActionNotice.failure(error)));
    }
  }

  static String _fmt(double n) => n % 1 == 0 ? n.toInt().toString() : n.toString();
}

import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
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

  InventoryLoaded({
    required this.items,
    this.shoppingList,
    this.isGeneratingShoppingList = false,
  });

  InventoryLoaded copyWith({
    List<InventoryItemModel>? items,
    ShoppingListModel? shoppingList,
    bool? isGeneratingShoppingList,
  }) {
    return InventoryLoaded(
      items: items ?? this.items,
      shoppingList: shoppingList ?? this.shoppingList,
      isGeneratingShoppingList: isGeneratingShoppingList ?? this.isGeneratingShoppingList,
    );
  }

  @override
  List<Object?> get props => [items, shoppingList, isGeneratingShoppingList];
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
}

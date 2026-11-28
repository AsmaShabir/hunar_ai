import 'package:equatable/equatable.dart';
import 'package:flutter_bloc/flutter_bloc.dart';
import '../../data/models/order_model.dart';
import '../../data/repositories/orders_repository.dart';

abstract class OrdersEvent extends Equatable {
  @override
  List<Object?> get props => [];
}

class LoadOrders extends OrdersEvent {
  final String? status;
  final String? search;

  LoadOrders({this.status, this.search});

  @override
  List<Object?> get props => [status, search];
}

class ChangeOrderStatus extends OrdersEvent {
  final int orderId;
  final String newStatus;

  ChangeOrderStatus({required this.orderId, required this.newStatus});

  @override
  List<Object?> get props => [orderId, newStatus];
}

abstract class OrdersState extends Equatable {
  @override
  List<Object?> get props => [];
}

class OrdersInitial extends OrdersState {}
class OrdersLoading extends OrdersState {}

class OrdersLoaded extends OrdersState {
  final List<OrderModel> orders;
  final String selectedFilter;

  OrdersLoaded({required this.orders, this.selectedFilter = 'All'});

  @override
  List<Object?> get props => [orders, selectedFilter];
}

class OrdersError extends OrdersState {
  final String message;

  OrdersError({required this.message});

  @override
  List<Object?> get props => [message];
}

class OrdersBloc extends Bloc<OrdersEvent, OrdersState> {
  final OrdersRepository repository;

  OrdersBloc({required this.repository}) : super(OrdersInitial()) {
    on<LoadOrders>((event, emit) async {
      emit(OrdersLoading());
      try {
        final orders = await repository.getOrders(
          status: event.status,
          search: event.search,
        );
        emit(OrdersLoaded(
          orders: orders,
          selectedFilter: event.status ?? 'All',
        ));
      } catch (e) {
        emit(OrdersError(message: e.toString()));
      }
    });

    on<ChangeOrderStatus>((event, emit) async {
      try {
        await repository.updateOrderStatus(event.orderId, event.newStatus);
        final orders = await repository.getOrders();
        emit(OrdersLoaded(orders: orders));
      } catch (e) {
        // preserve or handle error
      }
    });
  }
}
